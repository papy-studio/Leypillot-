"""Connexion du consultant et profil (``/api/auth``, ``/api/moi``)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from leypilot.api.securite import ConsultantDep, SessionDep, authentifier, creer_jeton
from leypilot.commun.config import reglages
from leypilot.commun.modeles.plateforme import Utilisateur

routeur = APIRouter(prefix="/api", tags=["authentification"])


class Identifiants(BaseModel):
    email: str
    mot_de_passe: str


class Profil(BaseModel):
    id: int
    email: str
    nom: str
    role: str = "consultant"  # seul rôle de la plateforme

    @classmethod
    def depuis(cls, utilisateur: Utilisateur) -> Profil:
        return cls(id=utilisateur.id, email=utilisateur.email, nom=utilisateur.nom)


class Connexion(BaseModel):
    jeton: str
    expire_dans_secondes: int
    consultant: Profil


@routeur.post("/auth/connexion")
def se_connecter(identifiants: Identifiants, session: SessionDep) -> Connexion:
    utilisateur = authentifier(session, identifiants.email, identifiants.mot_de_passe)
    if utilisateur is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou mot de passe incorrect.")
    return Connexion(
        jeton=creer_jeton(utilisateur.id),
        expire_dans_secondes=reglages.jwt_duree_minutes * 60,
        consultant=Profil.depuis(utilisateur),
    )


@routeur.get("/moi")
def moi(consultant: ConsultantDep) -> Profil:
    return Profil.depuis(consultant)
