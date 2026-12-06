"""Tâche de nuit du lot 2 : changements collectés (lot 1) → mesures suivies.

Elle tourne juste après la collecte de 06:00 (et de 19:00 pendant le budget) :

1. lit les changements que le lot 1 a extraits depuis le dernier passage (``pour_lot2``) ;
2. les assemble avec leur document, dans l'ordre de la procédure (dépôt avant adoption) ;
3. rattache chaque changement à une mesure, la qualifie, la date et la résume (A2 à A5, S3) ;
4. refait les résumés laissés en attente après une panne du LLM ;
5. passe en « appliquée » les mesures dont la date d'entrée en vigueur est atteinte (A4).

Le dernier changement traité n'est pas stocké à part : c'est le plus grand identifiant
présent dans ``version_mesure`` ou ``rattachement_a_valider``. Un changement en échec
est journalisé et n'empêche pas les autres d'être traités.

Lancement manuel : ``python -m leypilot.taches.suivi_mesures``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from leypilot.collecte.depot import pour_lot2
from leypilot.commun.config import Reglages
from leypilot.commun.llm import CacheBase, ClientNonConfigure, ServiceLLM, creer_client
from leypilot.commun.modeles.mesure import RattachementAValider, VersionMesure
from leypilot.mesure.entree import ChangementDetecte, DocumentFiltre, assembler_tous
from leypilot.mesure.resume import creer_resumeur
from leypilot.mesure.suivi import SuiviMesures

journal = logging.getLogger(__name__)
SessionFactory = Callable[[], Session]


@dataclass
class BilanSuivi:
    """Ce que la nuit a produit ; rien n'est écarté sans raison."""

    traites: int = 0
    nouvelles_mesures: list[int] = field(default_factory=list)
    mesures_modifiees: list[int] = field(default_factory=list)
    a_valider: list[int] = field(default_factory=list)  # rattachements soumis au consultant
    retenus: list[tuple[int, str]] = field(default_factory=list)  # gardés par le lot 1
    erreurs: list[str] = field(default_factory=list)
    ignores: list[tuple[int, str]] = field(default_factory=list)  # rejetés dès le départ
    resumes_refaits: list[int] = field(default_factory=list)
    appliquees: list[int] = field(default_factory=list)

    def resume(self) -> str:
        return (
            f"{self.traites} changement(s) traité(s), "
            f"{len(self.nouvelles_mesures)} nouvelle(s) mesure(s), "
            f"{len(self.mesures_modifiees)} modifiée(s), "
            f"{len(self.a_valider)} rattachement(s) à valider, "
            f"{len(self.retenus)} retenu(s) par le lot 1, "
            f"{len(self.ignores)} ignoré(s) (déjà rejetés), "
            f"{len(self.resumes_refaits)} résumé(s) refait(s), "
            f"{len(self.appliquees)} mesure(s) entrée(s) en vigueur, "
            f"{len(self.erreurs)} erreur(s)"
        )


def dernier_changement_traite(session: Session) -> int:
    """Plus grand identifiant de changement déjà rattaché ou soumis au consultant."""
    rattaches = session.scalar(select(func.max(VersionMesure.changement_id))) or 0
    en_attente = session.scalar(select(func.max(RattachementAValider.changement_id))) or 0
    return max(rattaches, en_attente)


def creer_suivi(session: Session, configuration: Reglages | None = None) -> SuiviMesures:
    """Suivi avec le LLM du .env (cache en base), ou par gabarit si aucun n'est réglé."""
    client = creer_client(configuration)
    service = None
    if not isinstance(client, ClientNonConfigure):
        service = ServiceLLM(client, CacheBase(session))
    return SuiviMesures(session, resumeur=creer_resumeur(service), service_llm=service)


def suivre_mesures(
    session: Session, aujourd_hui: date, suivi: SuiviMesures | None = None
) -> BilanSuivi:
    """Traite tout ce que le lot 1 a livré depuis le dernier passage. Ne valide rien :
    c'est l'appelant qui fait le commit."""
    suivi = suivi or creer_suivi(session)
    bilan = BilanSuivi()

    livraison = pour_lot2(session, dernier_changement_traite(session))
    bilan.retenus = livraison.retenus
    documents = [DocumentFiltre.model_validate(filtre) for filtre, _ in livraison.paires]
    detectes = [ChangementDetecte.model_validate(detecte) for _, detecte in livraison.paires]
    changements, erreurs = assembler_tous(documents, detectes)
    bilan.erreurs.extend(erreurs)

    for changement in changements:
        try:
            with session.begin_nested():
                resultat = suivi.traiter(changement)
        except Exception as exc:  # un changement en échec ne bloque pas les autres
            journal.exception("Lot 2 : changement %s non traité.", changement.identifiant)
            bilan.erreurs.append(f"Changement {changement.identifiant} : {exc}")
            continue
        bilan.traites += 1
        bilan.erreurs.extend(f"Changement {changement.identifiant} : {e}" for e in resultat.erreurs)
        if resultat.ignore is not None:
            bilan.ignores.append((changement.identifiant, resultat.ignore))
        if resultat.en_attente_id is not None:
            bilan.a_valider.append(resultat.en_attente_id)
        elif resultat.mesure_id is not None:
            cible = bilan.nouvelles_mesures if resultat.nouvelle_mesure else bilan.mesures_modifiees
            if resultat.mesure_id not in cible:
                cible.append(resultat.mesure_id)

    bilan.resumes_refaits = suivi.relancer_resumes_en_attente()
    bilan.appliquees = suivi.appliquer_entrees_en_vigueur(aujourd_hui)
    return bilan


def executer_suivi_mesures(
    session_factory: SessionFactory,
    fuseau_horaire: str = "Europe/Paris",
    configuration: Reglages | None = None,
) -> BilanSuivi:
    """Point d'entrée planifié : une transaction pour toute la nuit du lot 2."""
    aujourd_hui = datetime.now(ZoneInfo(fuseau_horaire)).date()
    with session_factory() as session:
        bilan = suivre_mesures(session, aujourd_hui, creer_suivi(session, configuration))
        session.commit()
    journal.info("Lot 2 : %s.", bilan.resume())
    for erreur in bilan.erreurs:
        journal.warning("Lot 2 : %s", erreur)
    return bilan


def main() -> None:
    from leypilot.commun.config import reglages
    from leypilot.commun.database import SessionLocal

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    bilan = executer_suivi_mesures(SessionLocal, reglages.collecte_fuseau_horaire, reglages)
    print(bilan.resume())


if __name__ == "__main__":
    main()
