"""Tâche de nuit du lot 3 : mesures suivies (lot 2) → impacts chiffrés par client.

Elle tourne juste après le suivi des mesures. Pour chaque mesure en cours, elle relance
le moteur pour chaque client qui a déclaré le dispositif. Le moteur ne refait rien quand
rien n'a changé (même empreinte : même client, mêmes entrées, même mesure, mêmes
règles) ; il suffit donc de tout reprendre chaque nuit, sans repère à stocker.

Une mesure en échec est journalisée et n'empêche pas les autres d'être chiffrées.

Lancement manuel : ``python -m leypilot.taches.chiffrage``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from leypilot.calcul.clients import clients_concernes, entrees_client
from leypilot.calcul.enregistrement import chiffrer_et_enregistrer
from leypilot.commun.modeles.mesure import Mesure
from leypilot.mesure.requetes import NonChiffrable, vers_mesure_chiffrable, vue_mesure
from leypilot.mesure.schemas import StatutMesure

journal = logging.getLogger(__name__)
SessionFactory = Callable[[], Session]


@dataclass
class BilanChiffrage:
    mesures: int = 0
    impacts: int = 0
    ecartees: list[tuple[int, str]] = field(default_factory=list)  # (mesure, motif)
    erreurs: list[str] = field(default_factory=list)

    def resume(self) -> str:
        return (
            f"{self.mesures} mesure(s) chiffrée(s), {self.impacts} impact(s) à jour, "
            f"{len(self.ecartees)} mesure(s) non chiffrable(s), {len(self.erreurs)} erreur(s)"
        )


def chiffrer_mesures(session: Session, aujourd_hui: date) -> BilanChiffrage:
    """Chiffre toutes les mesures non abandonnées. Ne valide rien : l'appelant fait le commit."""
    bilan = BilanChiffrage()
    ids = session.scalars(
        select(Mesure.id).where(Mesure.statut != StatutMesure.ABANDONNEE).order_by(Mesure.id)
    ).all()
    for mesure_id in ids:
        vue = vue_mesure(session, mesure_id, aujourd_hui)
        if vue is None:
            continue
        try:
            mesure = vers_mesure_chiffrable(vue)
        except NonChiffrable as motif:
            bilan.ecartees.append((mesure_id, str(motif)))
            continue
        try:
            with session.begin_nested():
                clients = clients_concernes(session, mesure.dispositif)
                for client in clients:
                    entrees = entrees_client(session, client, mesure.dispositif)
                    chiffrer_et_enregistrer(
                        session, client.id, entrees, mesure, mesure.date_effet.year
                    )
        except Exception as exc:  # une mesure en échec ne bloque pas les autres
            journal.exception("Lot 3 : mesure %s non chiffrée.", mesure_id)
            bilan.erreurs.append(f"Mesure {mesure_id} : {exc}")
            continue
        bilan.mesures += 1
        bilan.impacts += len(clients)
    return bilan


def executer_chiffrage(
    session_factory: SessionFactory, fuseau_horaire: str = "Europe/Paris"
) -> BilanChiffrage:
    """Point d'entrée planifié : une transaction pour tout le chiffrage de la nuit."""
    aujourd_hui = datetime.now(ZoneInfo(fuseau_horaire)).date()
    with session_factory() as session:
        bilan = chiffrer_mesures(session, aujourd_hui)
        session.commit()
    journal.info("Lot 3 : %s.", bilan.resume())
    for mesure_id, motif in bilan.ecartees:
        journal.info("Lot 3 : mesure %s non chiffrable : %s", mesure_id, motif)
    for erreur in bilan.erreurs:
        journal.warning("Lot 3 : %s", erreur)
    return bilan


def main() -> None:
    from leypilot.commun.config import reglages
    from leypilot.commun.database import SessionLocal

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    print(executer_chiffrage(SessionLocal, reglages.collecte_fuseau_horaire).resume())


if __name__ == "__main__":
    main()
