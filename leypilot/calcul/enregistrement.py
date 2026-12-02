"""Enregistrer les chiffrages et les brouillons de règle en base (lot 3, P3)."""

from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from leypilot.calcul.interface import MesureChiffrable
from leypilot.calcul.moteur import DISPOSITIFS_GERES, VERSION_MOTEUR, simuler_mesure
from leypilot.calcul.parametres import charger, empreinte_regles
from leypilot.commun.modeles.calcul import Calcul, RegleProposee


def en_json(donnees: dict) -> dict:
    """Rend un dict stockable en JSON : Decimal et date deviennent du texte."""
    return json.loads(json.dumps(donnees, default=str))


def chiffrer_et_enregistrer(
    session: Session, client_id: int, entrees: dict, mesure: MesureChiffrable, exercice: int
) -> Calcul:
    """Lance le moteur et écrit le résultat dans la table calcul.

    Même empreinte (même client, mêmes entrées, même mesure, mêmes règles) = même calcul :
    on renvoie la ligne existante au lieu d'en créer une autre.
    """
    gere = mesure.dispositif in DISPOSITIFS_GERES
    regles = empreinte_regles(mesure.dispositif) if gere else ""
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
        entrees_json=en_json(entrees),
        mesure_json=mesure.model_dump(mode="json"),
        regles_json=en_json(charger(mesure.dispositif)) if gere else {},
        empreinte_regles=regles,
        version_moteur=VERSION_MOTEUR,
        empreinte=resultat.empreinte,
    )
    session.add(calcul)
    session.flush()
    return calcul


def rejouer(calcul: Calcul) -> bool:
    """Refait le calcul avec les règles stockées dans la ligne (pas le YAML du jour).
    True si on retrouve exactement le même statut et les mêmes montants."""
    mesure = MesureChiffrable(**calcul.mesure_json)
    resultat = simuler_mesure(
        calcul.client_id,
        calcul.entrees_json,
        mesure,
        calcul.exercice,
        parametres=calcul.regles_json or None,
    )
    return (
        resultat.statut == calcul.statut
        and resultat.aide_loi_actuelle == calcul.aide_loi_actuelle
        and resultat.aide_reforme == calcul.aide_reforme
        and resultat.ecart == calcul.ecart
    )


def regles_ont_change(calcul: Calcul) -> bool:
    """True si le YAML a changé depuis ce calcul (par exemple l'expert a validé une règle)."""
    if not calcul.empreinte_regles:
        return False
    return empreinte_regles(calcul.dispositif) != calcul.empreinte_regles


def proposer_regle(session: Session, mesure: MesureChiffrable) -> RegleProposee:
    """Crée le brouillon de règle (statut « en_attente ») que l'expert validera.

    S'il existe déjà un brouillon en attente pour cette mesure, on le renvoie.
    Pour l'instant le brouillon vient directement de la mesure ; la couche LLM de P2
    le préparera au sprint 3. Il ne contient jamais de montant calculé.
    """
    existant = session.scalar(
        select(RegleProposee).where(
            RegleProposee.mesure_id == mesure.mesure_id,
            RegleProposee.statut == "en_attente",
        )
    )
    if existant is not None:
        return existant

    regle = RegleProposee(
        mesure_id=mesure.mesure_id,
        dispositif=mesure.dispositif,
        parametre_openfisca=mesure.parametre,
        ancienne_valeur=mesure.ancienne_valeur,
        nouvelle_valeur=mesure.nouvelle_valeur,
        date_effet=mesure.date_effet,
        citation=mesure.citation,
        brouillon_json=mesure.model_dump(mode="json"),
    )
    session.add(regle)
    session.flush()
    return regle
