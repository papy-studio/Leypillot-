"""Enregistrer les chiffrages (tables impact et calcul) et les brouillons de règle (lot 3, P3)."""

from __future__ import annotations

import json
import subprocess
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from leypilot.calcul.interface import EtapeTrace, MesureChiffrable, ResultatSimulation
from leypilot.calcul.moteur import DISPOSITIFS_GERES, VERSION_MOTEUR, simuler_mesure
from leypilot.calcul.parametres import charger, chemin, empreinte_regles
from leypilot.commun.modeles.calcul import Calcul, Impact, RegleProposee

SCENARIOS = ("loi_actuelle", "reforme")


def en_json(donnees: dict) -> dict:
    """Rend un dict stockable en JSON : Decimal et date deviennent du texte."""
    return json.loads(json.dumps(donnees, default=str))


def commit_regles(dispositif: str) -> str | None:
    """Dernier commit Git qui a modifié le YAML du dispositif (None si Git n'est pas là)."""
    try:
        sortie = subprocess.run(
            ["git", "log", "-1", "--format=%H", "--", str(chemin(dispositif))],
            capture_output=True,
            text=True,
            check=True,
            cwd=chemin(dispositif).parent,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return sortie.stdout.strip() or None


def _montant_et_trace(resultat: ResultatSimulation, scenario: str):
    if scenario == "loi_actuelle":
        return resultat.aide_loi_actuelle, resultat.trace_loi_actuelle
    return resultat.aide_reforme, resultat.trace_reforme


def _trace(resultat: ResultatSimulation, etapes: list[EtapeTrace]) -> dict:
    return {
        "statut": resultat.statut,
        "motif": resultat.motif,
        "provisoire": resultat.provisoire,
        "champs_manquants": resultat.champs_manquants,
        "etapes": [e.model_dump(mode="json") for e in etapes],
    }


def chiffrer_et_enregistrer(
    session: Session, client_id: int, entrees: dict, mesure: MesureChiffrable, exercice: int
) -> Impact:
    """Lance le moteur, met à jour l'impact (mesure, client) et ajoute un calcul par scénario.

    Même empreinte (même client, mêmes entrées, même mesure, mêmes règles) = rien de nouveau :
    on renvoie l'impact tel quel. Sinon, les anciens calculs restent en base (historique).
    """
    gere = mesure.dispositif in DISPOSITIFS_GERES
    resultat = simuler_mesure(client_id, entrees, mesure, exercice)

    impact = session.scalar(
        select(Impact).where(Impact.mesure_id == mesure.mesure_id, Impact.client_id == client_id)
    )
    if impact is not None and session.scalar(
        select(Calcul).where(Calcul.impact_id == impact.id, Calcul.empreinte == resultat.empreinte)
    ):
        return impact

    if impact is None:
        impact = Impact(mesure_id=mesure.mesure_id, client_id=client_id)
        session.add(impact)
    impact.aide_exposee = resultat.aide_loi_actuelle
    impact.ecart = resultat.ecart
    impact.statut_chiffrage = resultat.statut
    impact.profil_incomplet = bool(resultat.champs_manquants)
    session.flush()

    stockees = en_json(
        {
            "client_id": client_id,
            "profil": entrees,
            "mesure": mesure.model_dump(mode="json"),
            "exercice": exercice,
            "regles": charger(mesure.dispositif) if gere else {},
            "empreinte_regles": empreinte_regles(mesure.dispositif) if gere else "",
        }
    )
    commit = commit_regles(mesure.dispositif) if gere else None
    for scenario in SCENARIOS:
        montant, etapes = _montant_et_trace(resultat, scenario)
        session.add(
            Calcul(
                impact_id=impact.id,
                scenario=scenario,
                entrees=stockees,
                resultat=montant,
                trace=_trace(resultat, etapes),
                commit_regles=commit,
                version_moteur=VERSION_MOTEUR,
                empreinte=resultat.empreinte,
            )
        )
    session.flush()
    return impact


def calculs_actuels(session: Session, impact: Impact) -> dict[str, Calcul]:
    """Les deux derniers calculs d'un impact, par scénario."""
    lignes = session.scalars(
        select(Calcul).where(Calcul.impact_id == impact.id).order_by(Calcul.id)
    ).all()
    return {calcul.scenario: calcul for calcul in lignes}


def rejouer(calcul: Calcul) -> bool:
    """Refait le calcul avec les entrées et les règles stockées (pas le YAML du jour).
    True si on retrouve exactement le même montant et le même statut."""
    e = calcul.entrees
    mesure = MesureChiffrable(**e["mesure"])
    resultat = simuler_mesure(
        e["client_id"], e["profil"], mesure, e["exercice"], parametres=e["regles"] or None
    )
    montant, _ = _montant_et_trace(resultat, calcul.scenario)
    attendu = None if calcul.resultat is None else Decimal(calcul.resultat)
    return montant == attendu and resultat.statut == calcul.trace["statut"]


def regles_ont_change(calcul: Calcul) -> bool:
    """True si le YAML a changé depuis ce calcul (par exemple un consultant a validé une règle)."""
    ancienne = calcul.entrees.get("empreinte_regles")
    if not ancienne:
        return False
    return empreinte_regles(calcul.entrees["mesure"]["dispositif"]) != ancienne


def proposer_regle(session: Session, mesure: MesureChiffrable) -> RegleProposee:
    """Crée le brouillon de règle (statut « en_attente ») qu'un consultant validera.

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
