"""Planification P5 de la collecte des sources officielles."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.orm import Session

from leypilot.commun.config import Reglages, reglages

journal = logging.getLogger(__name__)
SessionFactory = Callable[[], Session]


@dataclass(frozen=True)
class CibleSenat:
    session: str
    texte: str
    commission: bool = False


def lire_cibles_senat(configuration: str) -> tuple[CibleSenat, ...]:
    cibles: list[CibleSenat] = []
    for specification in configuration.split(","):
        specification = specification.strip()
        if not specification:
            continue
        morceaux = [morceau.strip() for morceau in specification.split(":")]
        if len(morceaux) not in (2, 3) or not morceaux[0] or not morceaux[1]:
            raise ValueError(
                "SENAT_CIBLES doit contenir session:texte, éventuellement suivi de :commission"
            )
        commission = len(morceaux) == 3 and morceaux[2] == "commission"
        if len(morceaux) == 3 and not commission:
            raise ValueError("Le troisième élément de SENAT_CIBLES doit être « commission »")
        cibles.append(CibleSenat(morceaux[0], morceaux[1], commission))
    return tuple(cibles)


def construire_connecteurs(configuration: Reglages | None = None) -> tuple[Any, ...]:
    """Construit les connecteurs P1 à partir des réglages explicites de la plateforme."""
    configuration = configuration or reglages
    from leypilot.collecte.config import reglages_collecte
    from leypilot.collecte.sources.assemblee import ConnecteurAN
    from leypilot.collecte.sources.bofip import ConnecteurBOFiP
    from leypilot.collecte.sources.jorf import ConnecteurJORF
    from leypilot.collecte.sources.legi import ConnecteurLEGI
    from leypilot.collecte.sources.senat import ConnecteurSenat

    dossier = reglages_collecte().dossier_donnees_brutes
    cibles_senat = lire_cibles_senat(configuration.senat_cibles)
    if not cibles_senat:
        raise ValueError(
            "Configure au moins une cible session:texte dans SENAT_CIBLES "
            "avant d'activer la collecte."
        )

    return (
        ConnecteurJORF(dossier),
        ConnecteurLEGI(dossier),
        ConnecteurAN(dossier),
        *(
            ConnecteurSenat(dossier, cible.session, cible.texte, cible.commission)
            for cible in cibles_senat
        ),
        ConnecteurBOFiP(dossier),
    )


def executer_collectes(
    session_factory: SessionFactory,
    connecteurs: Sequence[Any],
    fuseau_horaire: str,
    executer_connecteur: Callable[[Session, Any, date], Any] | None = None,
    ensuite: Sequence[Callable[[SessionFactory], Any]] = (),
) -> None:
    """Exécute chaque connecteur avec la même date de rattrapage, puis valide la session.

    Les tâches ``ensuite`` (lot 2, puis les lots suivants) tournent après le commit de la
    collecte, chacune dans sa propre transaction : l'échec de l'une n'annule ni la
    collecte ni les autres."""
    if not connecteurs:
        raise ValueError("La collecte planifiée nécessite au moins un connecteur.")
    if executer_connecteur is None:
        from leypilot.collecte.tache_nuit import executer_connecteur as lancer

        executer_connecteur = lancer

    depuis = datetime.now(ZoneInfo(fuseau_horaire)).date() - timedelta(days=1)
    with session_factory() as session:
        for connecteur in connecteurs:
            executer_connecteur(session, connecteur, depuis)
        session.commit()
    for tache in ensuite:
        try:
            tache(session_factory)
        except Exception:
            journal.exception("Tâche après collecte en échec : %r", tache)


def creer_planificateur_collecte(
    session_factory: SessionFactory,
    connecteurs: Sequence[Any],
    fuseau_horaire: str = "Europe/Paris",
    budget_examen: bool = False,
    ensuite: Sequence[Callable[[SessionFactory], Any]] = (),
) -> BackgroundScheduler:
    """Planifie la collecte à 06:00, et à 19:00 uniquement pendant l'examen du budget."""
    timezone = ZoneInfo(fuseau_horaire)
    scheduler = BackgroundScheduler(timezone=timezone)
    arguments = (session_factory, tuple(connecteurs), fuseau_horaire)
    options = {"ensuite": tuple(ensuite)}
    scheduler.add_job(
        executer_collectes,
        CronTrigger(hour=6, minute=0, timezone=timezone),
        args=arguments,
        kwargs=options,
        id="collecte-06h",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    if budget_examen:
        scheduler.add_job(
            executer_collectes,
            CronTrigger(hour=19, minute=0, timezone=timezone),
            args=arguments,
            kwargs=options,
            id="collecte-19h-budget",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
    journal.info(
        "Planificateur de collecte configuré : 06:00%s (%s)",
        " et 19:00 pendant l'examen du budget" if budget_examen else "",
        fuseau_horaire,
    )
    return scheduler


def main() -> int:
    """Lance la collecte une fois, tout de suite, puis la chaîne P2 → P3 → P4 : exactement
    le travail de 06:00, sans attendre le planificateur.

        python -m leypilot.taches.collecte
    """
    from leypilot.api.main import _chaine_apres_collecte
    from leypilot.commun.database import SessionLocal

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s"
    )
    executer_collectes(
        SessionLocal,
        construire_connecteurs(reglages),
        reglages.collecte_fuseau_horaire,
        ensuite=_chaine_apres_collecte(),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
