"""Enregistrer les chiffrages et les brouillons de règle en base (lot 3, P3)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from leypilot.calcul.interface import MesureChiffrable
from leypilot.calcul.moteur import DISPOSITIFS_GERES, VERSION_MOTEUR, simuler_mesure
from leypilot.calcul.parametres import empreinte_regles
from leypilot.commun.modeles.calcul import Calcul, RegleProposee


def chiffrer_et_enregistrer(
    session: Session, client_id: int, entrees: dict, mesure: MesureChiffrable, exercice: int
) -> Calcul:
    """Lance le moteur et écrit le résultat dans la table calcul.

    Même empreinte = même calcul : on renvoie la ligne existante au lieu d'en créer une autre.
    """
    regles = empreinte_regles(mesure.dispositif) if mesure.dispositif in DISPOSITIFS_GERES else ""
    resultat = simuler_mesure(client_id, entrees, mesure, exercice)

    existant = session.scalar(select(Calcul).where(Calcul.empreinte == resultat.empreinte))
    if existant is not None:
        return existant

    calcul = Calcul(
        client_id=client_id,
        mesure_id=mesure.mesure_id,
        dispositif=mesure.dispositif,
        exercice=exercice,
        aide_loi_actuelle=resultat.aide_loi_actuelle,
        aide_reforme=resultat.aide_reforme,
        ecart=resultat.ecart,
        statut=resultat.statut,
        motif=resultat.motif,
        provisoire=resultat.provisoire,
        champs_manquants=resultat.champs_manquants,
        trace_json={
            "loi_actuelle": [e.model_dump(mode="json") for e in resultat.trace_loi_actuelle],
            "reforme": [e.model_dump(mode="json") for e in resultat.trace_reforme],
        },
        entrees_json=entrees,
        mesure_json=mesure.model_dump(mode="json"),
        empreinte_regles=regles,
        version_moteur=VERSION_MOTEUR,
        empreinte=resultat.empreinte,
    )
    session.add(calcul)
    session.flush()
    return calcul


def rejouer(calcul: Calcul) -> bool:
    """Refait le calcul à partir de ce qui est stocké. True si on retrouve le même résultat."""
    mesure = MesureChiffrable(**calcul.mesure_json)
    resultat = simuler_mesure(calcul.client_id, calcul.entrees_json, mesure, calcul.exercice)
    return resultat.empreinte == calcul.empreinte and resultat.ecart == calcul.ecart


def proposer_regle(session: Session, mesure: MesureChiffrable) -> RegleProposee:
    """Crée le brouillon de règle (statut « brouillon ») que l'expert validera.

    Pour l'instant le brouillon vient directement de la mesure ; la couche LLM de P2
    le préparera au sprint 3. Il ne contient jamais de montant calculé.
    """
    regle = RegleProposee(
        mesure_id=mesure.mesure_id,
        dispositif=mesure.dispositif,
        parametre=mesure.parametre,
        ancienne_valeur=mesure.ancienne_valeur,
        nouvelle_valeur=mesure.nouvelle_valeur,
        date_effet=mesure.date_effet,
        citation=mesure.citation,
        brouillon_json=mesure.model_dump(mode="json"),
    )
    session.add(regle)
    session.flush()
    return regle
