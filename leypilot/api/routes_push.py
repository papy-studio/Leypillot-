"""Abonnement aux notifications Web Push (``/api/push``)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from leypilot.api.securite import ConsultantDep, SessionDep
from leypilot.commun.config import reglages
from leypilot.commun.modeles.plateforme import AbonnementPush

routeur = APIRouter(prefix="/api/push", tags=["web push"])


class Cles(BaseModel):
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)


class Abonnement(BaseModel):
    """Format renvoyé par ``PushSubscription.toJSON()`` dans le navigateur."""

    endpoint: str = Field(pattern=r"^https://", max_length=1000)
    keys: Cles


class Desabonnement(BaseModel):
    endpoint: str


@routeur.get("/cle-publique")
def cle_publique() -> dict[str, str]:
    if not reglages.vapid_public_key:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Notifications indisponibles : VAPID_PUBLIC_KEY n'est pas configurée.",
        )
    return {"cle": reglages.vapid_public_key}


@routeur.post("/abonnements", status_code=status.HTTP_204_NO_CONTENT)
def s_abonner(abonnement: Abonnement, consultant: ConsultantDep, session: SessionDep) -> Response:
    existant = session.scalar(
        select(AbonnementPush).where(AbonnementPush.endpoint == abonnement.endpoint)
    )
    if existant is None:
        existant = AbonnementPush(endpoint=abonnement.endpoint)
        session.add(existant)
    existant.utilisateur_id = consultant.id
    existant.p256dh = abonnement.keys.p256dh
    existant.auth = abonnement.keys.auth
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@routeur.post("/desabonnement", status_code=status.HTTP_204_NO_CONTENT)
def se_desabonner(
    desabonnement: Desabonnement, consultant: ConsultantDep, session: SessionDep
) -> Response:
    existant = session.scalar(
        select(AbonnementPush).where(
            AbonnementPush.endpoint == desabonnement.endpoint,
            AbonnementPush.utilisateur_id == consultant.id,
        )
    )
    if existant is not None:
        session.delete(existant)
        session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
