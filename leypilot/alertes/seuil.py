"""Score d'importance et règle d'urgence (S5 / G1) — 100 % déterministe.

Score (0 à 100) d'une mesure pour UN consultant :

    score = 100 × ( 0.35 × statut      # où en est le texte
                  + 0.25 × ampleur     # taille relative du changement
                  + 0.25 × exposition  # aide exposée du portefeuille / montant de référence
                  + 0.15 × proximite ) # jours avant entrée en vigueur

La mesure est notifiée si ``score >= seuil_score`` du consultant.

Urgence (phase 1, anticipation) : l'alerte est « urgente » si les TROIS
conditions sont réunies, sinon « information » :
  1. le texte est voté (``STATUTS_VOTES``) — pas d'urgence sur un texte non voté ;
  2. au moins un client a une aide exposée >= ``seuil_urgence_eur`` ;
  3. l'entrée en vigueur est connue et dans <= ``delai_urgence_jours`` jours.

Aucun montant ne vient du LLM : l'aide exposée est l'aide DÉCLARÉE du client.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from .modeles import ExpositionClient, MesureEntrante, ParametresConsultant

POIDS = {"statut": 0.35, "ampleur": 0.25, "exposition": 0.25, "proximite": 0.15}

# Statuts de la machine à états du lot 2 (``leypilot.mesure.schemas.StatutMesure``)
# -> avancement (0 à 1). Un amendement adopté laisse la mesure « proposee ».
POIDS_STATUT: dict[str, float] = {
    "proposee": 0.30,
    "votee": 0.75,
    "publiee": 1.00,
    "appliquee": 1.00,
}
POIDS_STATUT_INCONNU = 0.30

STATUTS_VOTES = frozenset({"votee", "publiee", "appliquee"})
STATUTS_FERMES = frozenset({"abandonnee"})  # rejet, suppression ou censure

AMPLEUR_NON_NUMERIQUE = 0.5  # changement de condition (texte), ampleur inconnue
PROXIMITE_DATE_INCONNUE = 0.3
HORIZON_PROXIMITE_JOURS = 180

_NOMBRE = re.compile(r"-?\d+(?:[.,]\d+)?")


def valeur_numerique(v: float | int | str | None) -> float | None:
    """Valeur numérique d'un paramètre, ou None.

    '30 %' -> 0.30 ; '0,3' -> 0.3 ; 400000 -> 400000.0 ; 'moins de 8 ans' -> 8.0."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    texte = v.replace(" ", " ").replace(" ", "")
    m = _NOMBRE.search(texte)
    if not m:
        return None
    nombre = float(m.group().replace(",", "."))
    return nombre / 100 if "%" in texte else nombre


def ampleur(mesure: MesureEntrante) -> float:
    """Variation relative |nouveau - ancien| / |ancien|, plafonnée à 1."""
    if (mesure.ancienne_valeur is None) != (mesure.nouvelle_valeur is None):
        return 1.0  # paramètre créé ou abrogé = changement maximal
    ancien = valeur_numerique(mesure.ancienne_valeur)
    nouveau = valeur_numerique(mesure.nouvelle_valeur)
    if ancien is None or nouveau is None:
        return AMPLEUR_NON_NUMERIQUE
    if ancien == 0:
        return 1.0 if nouveau != 0 else 0.0
    return min(1.0, abs(nouveau - ancien) / abs(ancien))


def jours_restants(mesure: MesureEntrante, aujourd_hui: date) -> int | None:
    if mesure.date_entree_vigueur is None:
        return None
    return (mesure.date_entree_vigueur - aujourd_hui).days


def proximite(jours: int | None) -> float:
    if jours is None:
        return PROXIMITE_DATE_INCONNUE
    if jours <= 0:
        return 1.0
    return max(0.0, 1.0 - jours / HORIZON_PROXIMITE_JOURS)


def poids_statut(statut: str) -> float:
    return POIDS_STATUT.get(statut, POIDS_STATUT_INCONNU)


def calculer_score(
    mesure: MesureEntrante,
    expositions: Iterable[ExpositionClient],
    params: ParametresConsultant,
    aujourd_hui: date,
) -> tuple[float, dict]:
    """Retourne (score 0-100, détail des composantes pour l'explicabilité)."""
    expositions = list(expositions)
    total = sum((e.aide_exposee_eur for e in expositions), Decimal("0"))
    j = jours_restants(mesure, aujourd_hui)

    composantes = {
        "statut": poids_statut(mesure.statut),
        "ampleur": ampleur(mesure),
        "exposition": min(1.0, float(total / params.montant_reference_eur)) if total > 0 else 0.0,
        "proximite": proximite(j),
    }
    score = 100 * sum(POIDS[k] * v for k, v in composantes.items())
    score = round(min(100.0, max(0.0, score)), 2)

    detail = {
        "composantes": {k: round(v, 4) for k, v in composantes.items()},
        "poids": POIDS,
        "aide_exposee_totale_eur": str(total),
        "montant_reference_eur": str(params.montant_reference_eur),
        "jours_restants": j,
        "date_certaine": mesure.date_certaine,
        "statut_connu": mesure.statut in POIDS_STATUT,
        "a_verifier": mesure.a_verifier,
        "seuil_score": params.seuil_score,
    }
    return score, detail


def determiner_niveau(
    mesure: MesureEntrante,
    expositions: Iterable[ExpositionClient],
    params: ParametresConsultant,
    aujourd_hui: date,
) -> tuple[str, list[str]]:
    """Retourne ('urgent' | 'information', raisons lisibles)."""
    expositions = list(expositions)
    raisons: list[str] = []

    vote = mesure.statut in STATUTS_VOTES
    max_client = max((e.aide_exposee_eur for e in expositions), default=Decimal("0"))
    j = jours_restants(mesure, aujourd_hui)

    if not vote:
        raisons.append("texte non voté : anticipation, pas d'urgence")
    if max_client < params.seuil_urgence_eur:
        raisons.append(f"aide exposée max {max_client} € < seuil {params.seuil_urgence_eur} €")
    if j is None:
        raisons.append("date d'entrée en vigueur inconnue")
    elif j > params.delai_urgence_jours:
        raisons.append(f"entrée en vigueur dans {j} j > {params.delai_urgence_jours} j")

    if not raisons:
        return "urgent", [
            f"texte voté, aide exposée {max_client} € >= {params.seuil_urgence_eur} €, "
            f"entrée en vigueur dans {j} j"
        ]
    return "information", raisons
