"""Surveillance de source-demo : Leypilot reste branché sur le site de démonstration.

Toutes les ``SOURCE_DEMO_INTERVALLE`` secondes (5 par défaut), une requête conditionnelle
sur le flux du site (``If-None-Match``) : tant que rien n'a été déposé, le site répond
304 et rien d'autre ne se passe. Dès qu'un document arrive, Leypilot le collecte comme
une source officielle (lot 1), puis lance aussitôt la chaîne de nuit : mesures (lot 2),
chiffrage (lot 3), alertes et actions (lot 4). L'alerte paraît donc quelques secondes
après le dépôt, au lieu d'attendre la collecte de 6 h.

Pourquoi une relecture fréquente plutôt qu'une notification poussée par le site : c'est
le fonctionnement des vraies sources (Leypilot va chercher, la source ne sait rien de
lui), et chaque côté peut redémarrer sans que l'autre le remarque. Une coupure du site
est inscrite une fois en supervision, pas toutes les 5 secondes.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.orm import Session

from leypilot.collecte.sources.base import Source
from leypilot.collecte.sources.source_demo import ConnecteurSourceDemo
from leypilot.collecte.tache_nuit import executer_connecteur
from leypilot.commun.base import maintenant
from leypilot.commun.modeles.collecte import ExecutionCollecte

journal = logging.getLogger(__name__)
PAUSE_APRES_ECHEC = timedelta(minutes=1)
SessionFactory = Callable[[], Session]


class Surveillance:
    """Un passage de surveillance ; garde l'état de la connexion entre deux passages."""

    def __init__(
        self,
        session_factory: SessionFactory,
        connecteur: ConnecteurSourceDemo,
        fuseau_horaire: str = "Europe/Paris",
        ensuite: Sequence[Callable[[SessionFactory], Any]] = (),
    ) -> None:
        self.session_factory = session_factory
        self.connecteur = connecteur
        self.fuseau_horaire = fuseau_horaire
        self.ensuite = tuple(ensuite)
        self.joignable: bool | None = None  # None : pas encore essayé
        # Au premier flux lu après un démarrage, la chaîne tourne une fois même sans
        # nouveauté : elle rattrape ce qu'un arrêt de l'API aurait interrompu.
        self.rattrapage_fait = False
        # Après un échec d'enregistrement, le flux est relu au plus tôt une minute après
        # (pas toutes les 5 secondes, avec une trace à chaque fois).
        self.reprise_apres: datetime | None = None

    def __call__(self) -> int:
        """Renvoie le nombre de nouveaux documents enregistrés (0 si rien n'a changé)."""
        if self.reprise_apres is not None and datetime.now(UTC) < self.reprise_apres:
            return 0
        try:
            change = self.connecteur.verifier()
        except httpx.HTTPError as erreur:
            if self.joignable is not False:
                journal.warning("source-demo injoignable (%s) : nouvel essai en continu.", erreur)
                self._inscrire("echec", f"source-demo injoignable : {erreur}")
            self.joignable = False
            return 0
        if self.joignable is False:  # retour après une coupure : la supervision le montre
            journal.info("source-demo de nouveau joignable : %s", self.connecteur.url)
            self._inscrire("ok", "source-demo de nouveau joignable")
        elif self.joignable is None:
            journal.info("source-demo connectée : %s", self.connecteur.url)
            if not self.connecteur.flux:
                self._inscrire("ok", "source-demo connectée, aucun document déposé")
        self.joignable = True
        if not change:
            return 0
        if not self.connecteur.flux:  # site vidé ou encore vide : rien à collecter
            self.connecteur.valider()
            return 0

        hier = datetime.now(ZoneInfo(self.fuseau_horaire)).date() - timedelta(days=1)
        with self.session_factory() as session:
            bilan = executer_connecteur(session, self.connecteur, hier)
            session.commit()
        if bilan.erreur:  # ETag non retenu : le flux sera relu, dans une minute
            self.reprise_apres = datetime.now(UTC) + PAUSE_APRES_ECHEC
            return 0
        self.reprise_apres = None
        self.connecteur.valider()
        nouveaux = sum(len(r.nouveaux) for r in bilan.resultats)
        if nouveaux or not self.rattrapage_fait:
            self.rattrapage_fait = True
            journal.info("source-demo : %d nouveau(x) document(s), chaîne lots 2 → 4.", nouveaux)
            for tache in self.ensuite:
                try:
                    tache(self.session_factory)
                except Exception:
                    journal.exception("source-demo : tâche après collecte en échec : %r", tache)
        return nouveaux

    def _inscrire(self, statut: str, message: str) -> None:
        """Une ligne en supervision, à chaque changement d'état de la connexion."""
        try:
            with self.session_factory() as session:
                session.add(
                    ExecutionCollecte(
                        source=Source.DEMO,
                        statut=statut,
                        message=message,
                        ecarts=[],
                        nb_lus=len(self.connecteur.flux) if statut == "ok" else None,
                        fin=maintenant(),
                    )
                )
                session.commit()
        except Exception:  # la supervision ne doit jamais arrêter la surveillance
            journal.exception("source-demo : supervision non mise à jour")


def creer_surveillance_source_demo(
    session_factory: SessionFactory,
    connecteur: ConnecteurSourceDemo,
    intervalle_secondes: int = 5,
    fuseau_horaire: str = "Europe/Paris",
    ensuite: Sequence[Callable[[SessionFactory], Any]] = (),
) -> BackgroundScheduler:
    """Planificateur qui relit source-demo en continu (un seul passage à la fois)."""
    scheduler = BackgroundScheduler(timezone=ZoneInfo(fuseau_horaire))
    scheduler.add_job(
        Surveillance(session_factory, connecteur, fuseau_horaire, ensuite),
        IntervalTrigger(seconds=max(1, intervalle_secondes)),
        id="source-demo",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        next_run_time=datetime.now(ZoneInfo(fuseau_horaire)),
    )
    journal.info(
        "Surveillance de source-demo : %s toutes les %d s.", connecteur.url, intervalle_secondes
    )
    return scheduler
