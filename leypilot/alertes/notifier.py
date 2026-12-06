"""Notifications Web Push des alertes URGENTES, via la plateforme (lot 5).

Fonctions de P5 (``leypilot/api/push.py``) :
    envoyer_notification(
        session, consultant_id, notification_urgente(client, montant, semaines, alerte_id)
    )

Pas d'e-mail (principe du projet). Seules les alertes urgentes sont poussées : les alertes
« information » restent dans le centre de notifications, sans notification.
Si le module de P5 est introuvable, ``ImportError`` remonte : on ne perd pas une alerte
urgente en silence.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable

from .modeles import AlerteCalculee

log = logging.getLogger(__name__)


def _nombre(v) -> float | None:
    return None if v is None else float(v)  # accepte Decimal, int, ou chaîne issue du JSONB


def client_principal(clients: list[dict]) -> tuple[str | None, float | None]:
    """Client le plus touché et montant en jeu.

    On compare des quantités de même nature : les écarts chiffrés par P3 (ex. 40 000 € pour
    le client B) dès qu'au moins un client en a un, sinon les aides exposées.
    """
    if not clients:
        return None, None
    chiffres = [c for c in clients if _nombre(c.get("ecart_eur")) is not None]
    if chiffres:
        top = max(chiffres, key=lambda c: _nombre(c["ecart_eur"]) or 0.0)
        return top["raison_sociale"], _nombre(top["ecart_eur"])
    top = max(clients, key=lambda c: _nombre(c.get("aide_exposee_eur")) or 0.0)
    return top["raison_sociale"], _nombre(top.get("aide_exposee_eur")) or 0.0


def semaines_restantes(jours: int | None) -> int | None:
    return None if jours is None else max(0, round(jours / 7))


def vers_element(alerte_id: int, a: AlerteCalculee) -> dict:
    """Aplati une alerte fraîchement calculée au format attendu par ``envoyer_alertes_urgentes``."""
    return {
        "id": alerte_id,
        "consultant_id": a.consultant_id,
        "niveau": a.niveau,
        "jours_restants": a.jours_restants,
        "clients_concernes": [c.model_dump() for c in a.clients_concernes],
    }


def envoyer_alertes_urgentes(session, elements: Iterable[dict]) -> tuple[int, int]:
    """Pousse une notification par alerte urgente. Retourne (envoyées, échecs)."""
    from leypilot.api.push import envoyer_notification, notification_urgente  # lot 5

    envoyees = echecs = 0
    for e in elements:
        if e["niveau"] != "urgent":
            continue
        client, montant = client_principal(e["clients_concernes"])
        try:
            envoyer_notification(
                session,
                e["consultant_id"],
                notification_urgente(
                    client or "Client non précisé",
                    None if montant is None else round(montant),
                    semaines_restantes(e["jours_restants"]),
                    e["id"],
                ),
            )
            envoyees += 1
        except Exception:  # noqa: BLE001 - un échec ne doit pas bloquer les autres consultants
            echecs += 1
            log.exception("échec de la notification de l'alerte %s", e["id"])
    return envoyees, echecs
