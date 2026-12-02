"""Notifications Web Push (pas d'e-mail : les alertes passent par l'application).

Le lot 4 appelle ``envoyer_notification`` quand une alerte devient urgente ;
``notification_urgente`` fixe le contenu de ce message.

Générer les clés VAPID une fois, puis les copier dans le .env :

    python -m leypilot.api.push cles
"""

from __future__ import annotations

import base64
import json
import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pywebpush import WebPushException, webpush
from sqlalchemy import select
from sqlalchemy.orm import Session

from leypilot.commun.config import Reglages, reglages
from leypilot.commun.modeles.plateforme import AbonnementPush

journal = logging.getLogger(__name__)

# Fonction d'envoi, remplaçable dans les tests.
Envoyeur = Callable[..., Any]


@dataclass(frozen=True)
class Notification:
    titre: str
    corps: str
    url: str = "/#/alertes"
    etiquette: str | None = None  # regroupe les notifications d'une même alerte

    def charge(self) -> str:
        return json.dumps(
            {
                "titre": self.titre,
                "corps": self.corps,
                "url": self.url,
                "etiquette": self.etiquette,
            },
            ensure_ascii=False,
        )


def notification_urgente(
    client: str, montant_euros: int | None, semaines: int | None, alerte_id: int
) -> Notification:
    """Contenu d'une notification d'alerte urgente : qui, combien, dans combien de temps."""
    morceaux = []
    if montant_euros is not None:
        montant = f"{abs(montant_euros):,}".replace(",", " ")
        morceaux.append(f"{montant} € en jeu")
    if semaines is not None:
        morceaux.append(f"échéance dans {semaines} semaine{'s' if semaines > 1 else ''}")
    corps = ", ".join(morceaux) or "Une mesure touche ce client"
    return Notification(
        titre=f"Alerte urgente : {client}",
        corps=corps[0].upper() + corps[1:] + ".",
        url="/#/alertes",
        etiquette=f"alerte-{alerte_id}",
    )


def envoyer_notification(
    session: Session,
    utilisateur_id: int,
    notification: Notification,
    *,
    configuration: Reglages | None = None,
    envoyeur: Envoyeur = webpush,
) -> int:
    """Envoie la notification à tous les navigateurs du consultant ; renvoie le nombre d'envois.

    Un abonnement expiré (réponse 404 ou 410) est supprimé. Sans clés VAPID, rien n'est
    envoyé : l'alerte reste visible dans le centre d'alertes.
    """
    configuration = configuration or reglages
    if not (configuration.vapid_private_key and configuration.vapid_public_key):
        journal.warning("Web Push : clés VAPID absentes, notification non envoyée.")
        return 0
    abonnements = session.scalars(
        select(AbonnementPush).where(AbonnementPush.utilisateur_id == utilisateur_id)
    ).all()
    envoyes = 0
    for abonnement in abonnements:
        try:
            envoyeur(
                subscription_info={
                    "endpoint": abonnement.endpoint,
                    "keys": {"p256dh": abonnement.p256dh, "auth": abonnement.auth},
                },
                data=notification.charge(),
                vapid_private_key=configuration.vapid_private_key,
                vapid_claims={"sub": configuration.vapid_contact},
                ttl=24 * 3600,
            )
            envoyes += 1
        except WebPushException as erreur:
            code = getattr(erreur.response, "status_code", None)
            if code in (404, 410):
                session.delete(abonnement)
                journal.info("Web Push : abonnement expiré supprimé (%s).", code)
            else:
                journal.warning("Web Push : envoi refusé (%s).", erreur)
    session.commit()
    return envoyes


def generer_cles() -> tuple[str, str]:
    """Paire de clés VAPID : (clé publique, clé privée), en base64 URL sans remplissage."""
    privee = ec.generate_private_key(ec.SECP256R1())
    brute = privee.private_numbers().private_value.to_bytes(32, "big")
    publique = privee.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return _b64(publique), _b64(brute)


def _b64(donnees: bytes) -> str:
    return base64.urlsafe_b64encode(donnees).decode().rstrip("=")


if __name__ == "__main__":
    if sys.argv[1:] != ["cles"]:
        sys.exit("Usage : python -m leypilot.api.push cles")
    publique, privee = generer_cles()
    print(f"VAPID_PUBLIC_KEY={publique}")
    print(f"VAPID_PRIVATE_KEY={privee}")
