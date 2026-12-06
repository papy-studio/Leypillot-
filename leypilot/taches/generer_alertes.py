"""Tâche planifiée du lot 4 : mesures (lot 2) + impacts (lot 3) -> alertes -> notifications.

Lit la table ``mesure`` et la table ``impact`` ; n'écrit que dans ``alerte``.
Déclencheur : après le chiffrage de P3, dans la chaîne de nuit du planificateur (P5).
Connexion : celle de l'application (``DATABASE_URL``). En ligne de commande,
``LEYPILOT_DATABASE_URL`` permet d'utiliser le rôle ``leypilot_batch`` (BYPASSRLS).

    python -m leypilot.taches.generer_alertes generer [--date AAAA-MM-JJ]
    python -m leypilot.taches.generer_alertes relancer

Les alertes urgentes (nouvelles ou mises à jour) sont ensuite poussées en Web Push via
``leypilot.api.push`` (lot 5).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Callable
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from leypilot.alertes import depot, notifier
from leypilot.alertes.actions import proposer_actions
from leypilot.alertes.generateur import generer_alertes
from leypilot.alertes.suivi import AlerteSuivie, alertes_a_relancer

log = logging.getLogger("leypilot.alertes")


SessionFactory = Callable[[], Session]


def generer(session_factory: SessionFactory, aujourd_hui: date) -> tuple[int, int]:
    """Mesures + impacts -> alertes, puis notifications urgentes.

    Retourne (alertes enregistrées, notifications en échec)."""
    with session_factory() as session, session.begin():
        res = generer_alertes(
            depot.lire_mesures(session),
            depot.lire_expositions(session),
            depot.lire_parametres(session),
            aujourd_hui,
            alertes_existantes=depot.lire_alertes_existantes(session),
            nouvelles_deja_creees_aujourdhui=depot.compter_nouvelles_du_jour(session, aujourd_hui),
        )
        ids = depot.enregistrer_alertes(session, res.alertes)
        actions = proposer_actions(session, ids, aujourd_hui)  # G4
    log.info(
        "%d alerte(s) enregistrée(s), %d écartée(s), %d action(s) proposée(s)",
        len(ids),
        len(res.ecartees),
        len(actions),
    )
    for e in res.ecartees:
        log.debug("écartée : %s", e)

    elements = [notifier.vers_element(i, al) for i, al in zip(ids, res.alertes, strict=True)]
    with session_factory() as session:
        envoyees, echecs = notifier.envoyer_alertes_urgentes(session, elements)
        session.commit()
    log.info("%d notification(s) urgente(s) envoyée(s), %d échec(s)", envoyees, echecs)
    return len(ids), echecs


def relancer(session_factory: SessionFactory) -> tuple[int, int]:
    """Relance des alertes urgentes non lues. Retourne (relancées, notifications en échec)."""
    with session_factory() as session, session.begin():
        rows = session.execute(
            text("""
            SELECT id, consultant_id, niveau, version, mis_a_jour_le, nb_relances,
                   derniere_relance_le
            FROM alerte WHERE niveau = 'urgent'
        """)
        ).mappings()
        alertes = [AlerteSuivie(**r) for r in rows]
        lues = {
            r[0]: r[1]
            for r in session.execute(
                text("SELECT alerte_id, max(version_lue) FROM lecture_alerte GROUP BY alerte_id")
            )
        }
        ids = alertes_a_relancer(alertes, lues, depot.lire_parametres(session), datetime.now(UTC))
        depot.marquer_relancees(session, ids)
        elements = depot.lire_alertes_par_ids(session, ids)
    log.info("%d alerte(s) urgente(s) à relancer", len(ids))

    with session_factory() as session:
        envoyees, echecs = notifier.envoyer_alertes_urgentes(session, elements)
        session.commit()
    log.info("%d relance(s) envoyée(s), %d échec(s)", envoyees, echecs)
    return len(ids), echecs


def executer_alertes(
    session_factory: SessionFactory, fuseau_horaire: str = "Europe/Paris"
) -> tuple[int, int]:
    """Point d'entrée planifié, après le chiffrage du lot 3 : génération puis relances.

    Retourne (alertes enregistrées, alertes relancées)."""
    aujourd_hui = datetime.now(ZoneInfo(fuseau_horaire)).date()
    creees, _ = generer(session_factory, aujourd_hui)
    relancees, _ = relancer(session_factory)
    return creees, relancees


def _fabrique() -> SessionFactory:
    """Le rôle batch (BYPASSRLS) si LEYPILOT_DATABASE_URL est défini, sinon DATABASE_URL."""
    url = os.environ.get("LEYPILOT_DATABASE_URL")
    if not url:
        from leypilot.commun.database import SessionLocal

        return SessionLocal
    return sessionmaker(create_engine(url))


def cmd_generer(a: argparse.Namespace) -> int:
    aujourd_hui = date.fromisoformat(a.date) if a.date else date.today()
    _, echecs = generer(_fabrique(), aujourd_hui)
    return 1 if echecs else 0


def cmd_relancer(a: argparse.Namespace) -> int:
    _, echecs = relancer(_fabrique())
    return 1 if echecs else 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stderr,
    )
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="commande", required=True)

    g = sub.add_parser("generer", help="mesures + impacts -> alertes -> notifications urgentes")
    g.add_argument("--date", help="date de référence AAAA-MM-JJ (défaut : aujourd'hui)")
    g.set_defaults(func=cmd_generer)

    r = sub.add_parser("relancer", help="relance des alertes urgentes non lues")
    r.set_defaults(func=cmd_relancer)

    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
