"""G4 : actions proposées au consultant pour chaque client d'une alerte.

Les actions suivent le catalogue ``action_type`` (5 types, migration du lot 4). Le texte
est le gabarit du type, complété par les chiffres du moteur (jamais par le LLM). Une
action n'est jamais envoyée au client : le consultant décide (journal du lot 5).

Règle A5 (lot 2, vérifiée aussi par un déclencheur PostgreSQL) : aucune action sur une
mesure qui n'est pas au moins votée. Une mesure seulement proposée reste une information.

Règles de choix, client par client :

- profil incomplet → ``mettre_a_jour_profil`` (le moteur n'a pas pu chiffrer) ;
- baisse d'un taux ou d'un plafond, montant en jeu, date d'effet future
  → ``anticiper_depenses`` ;
- mesure au moins votée, montant en jeu → ``prevenir_client`` ;
- changement d'un seuil ou d'une condition (âge, effectif, chiffre d'affaires)
  → ``verifier_eligibilite``.

Une même action (alerte, client, type) n'est créée qu'une fois.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from leypilot.commun.modeles.alertes import ActionOrm, ActionTypeOrm, AlerteOrm
from leypilot.commun.modeles.mesure import Mesure

STATUTS_VOTES = {"votee", "publiee", "appliquee"}
PARAMETRES_MONTANT = ("taux", "plafond")
PARAMETRES_CONDITION = ("seuil", "age", "âge", "effectif", "chiffre_affaires", "condition")


@dataclass(frozen=True)
class ActionProposee:
    client_id: int
    action_type: str
    montant: Decimal | None
    delai: int | None


def _montant(valeur) -> Decimal | None:
    return None if valeur is None else Decimal(str(valeur))


def choisir_actions(
    parametre: str, statut: str, jours_restants: int | None, client: dict
) -> list[ActionProposee]:
    """Les types d'action qui conviennent à un client d'une alerte, du plus utile au moins."""
    if statut not in STATUTS_VOTES:  # A5
        return []
    client_id = int(client["client_id"])
    ecart = _montant(client.get("ecart_eur"))
    if not client.get("profil_complet", True):
        return [ActionProposee(client_id, "mettre_a_jour_profil", None, jours_restants)]
    en_jeu = ecart is not None and ecart > 0
    futur = jours_restants is not None and jours_restants > 0
    nom = parametre.lower()
    types: list[str] = []
    if en_jeu and futur and nom.startswith(PARAMETRES_MONTANT):
        types.append("anticiper_depenses")
    if en_jeu:
        types.append("prevenir_client")
    if any(mot in nom for mot in PARAMETRES_CONDITION):
        types.append("verifier_eligibilite")
    return [ActionProposee(client_id, t, ecart, jours_restants) for t in types]


def _euros(montant: Decimal | None) -> str:
    if montant is None:
        return "?"
    return f"{montant:,.0f}".replace(",", " ")


def rediger(gabarit: str, client: str, dispositif: str, action: ActionProposee) -> str:
    return gabarit.format(
        client=client,
        dispositif=dispositif,
        montant=_euros(action.montant),
        delai=action.delai if action.delai is not None else "?",
    )


def proposer_actions(session: Session, alerte_ids: list[int], aujourd_hui: date) -> list[int]:
    """Crée les actions des alertes données. Retourne les identifiants créés."""
    if not alerte_ids:
        return []
    catalogue = {
        t.code: t for t in session.scalars(select(ActionTypeOrm).where(ActionTypeOrm.actif))
    }
    existantes: set[tuple[int, int, str]] = set(
        (alerte_id, client_id, type_)
        for alerte_id, client_id, type_ in session.execute(
            select(ActionOrm.alerte_id, ActionOrm.client_id, ActionOrm.action_type).where(
                ActionOrm.alerte_id.in_(alerte_ids)
            )
        )
    )
    creees: list[ActionOrm] = []
    for alerte in session.scalars(select(AlerteOrm).where(AlerteOrm.id.in_(alerte_ids))):
        mesure = session.get(Mesure, alerte.mesure_id)
        if mesure is None:
            continue
        echeance = (
            aujourd_hui + timedelta(days=alerte.jours_restants)
            if alerte.jours_restants is not None and alerte.jours_restants > 0
            else None
        )
        for client in alerte.clients_concernes or []:
            for action in choisir_actions(
                mesure.parametre, alerte.statut_mesure, alerte.jours_restants, client
            ):
                type_action = catalogue.get(action.action_type)
                cle = (alerte.id, action.client_id, action.action_type)
                if type_action is None or cle in existantes:
                    continue
                existantes.add(cle)
                score = min(Decimal(100), (Decimal(type_action.priorite_defaut) + alerte.score) / 2)
                ligne = ActionOrm(
                    alerte_id=alerte.id,
                    client_id=action.client_id,
                    consultant_id=alerte.consultant_id,
                    action_type=action.action_type,
                    texte=rediger(
                        type_action.gabarit,
                        str(client.get("raison_sociale", "le client")),
                        str(mesure.dispositif),
                        action,
                    ),
                    score_priorite=score.quantize(Decimal("0.01")),
                    echeance=echeance,
                )
                session.add(ligne)
                creees.append(ligne)
    session.flush()
    return [ligne.id for ligne in creees]
