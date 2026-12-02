"""Authentification des consultants : mots de passe hachés et jetons JWT.

Un seul rôle existe sur la plateforme, le consultant : tout compte actif a accès à
tous les écrans. L'isolement des portefeuilles (un consultant ne voit que ses clients)
est assuré par le lot 4.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from leypilot.commun.config import Reglages, reglages
from leypilot.commun.database import SessionLocal
from leypilot.commun.modeles.plateforme import Utilisateur

ALGORITHME = "HS256"
# Paramètres scrypt (RFC 7914) : environ 16 Mo de mémoire par vérification.
_N, _R, _P = 2**14, 8, 1


def hacher_mot_de_passe(mot_de_passe: str) -> str:
    """Empreinte scrypt salée, au format ``scrypt$N$r$p$sel$empreinte``."""
    sel = secrets.token_bytes(16)
    empreinte = hashlib.scrypt(mot_de_passe.encode(), salt=sel, n=_N, r=_R, p=_P)
    return "$".join(
        ["scrypt", str(_N), str(_R), str(_P), _b64(sel), _b64(empreinte)],
    )


def verifier_mot_de_passe(mot_de_passe: str, stocke: str) -> bool:
    try:
        nom, n, r, p, sel, empreinte = stocke.split("$")
        if nom != "scrypt":
            return False
        calcule = hashlib.scrypt(
            mot_de_passe.encode(), salt=_d64(sel), n=int(n), r=int(r), p=int(p)
        )
    except ValueError:
        return False
    return hmac.compare_digest(calcule, _d64(empreinte))


def creer_jeton(utilisateur_id: int, configuration: Reglages | None = None) -> str:
    configuration = configuration or reglages
    _exiger_secret(configuration)
    maintenant = datetime.now(UTC)
    charge = {
        "sub": str(utilisateur_id),
        "iat": maintenant,
        "exp": maintenant + timedelta(minutes=configuration.jwt_duree_minutes),
    }
    return jwt.encode(charge, configuration.jwt_secret, algorithm=ALGORITHME)


def lire_jeton(jeton: str, configuration: Reglages | None = None) -> int:
    """Identifiant du consultant porté par le jeton ; ``HTTPException`` 401 sinon."""
    configuration = configuration or reglages
    _exiger_secret(configuration)
    try:
        charge = jwt.decode(
            jeton,
            configuration.jwt_secret,
            algorithms=[ALGORITHME],
            options={"require": ["exp", "sub"]},
        )
        return int(charge["sub"])
    except (jwt.InvalidTokenError, ValueError) as erreur:
        raise _non_authentifie("Jeton invalide ou expiré.") from erreur


def get_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
_bearer = HTTPBearer(auto_error=False)


def consultant_courant(
    session: SessionDep,
    identifiants: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Utilisateur:
    if identifiants is None:
        raise _non_authentifie("Connexion requise.")
    utilisateur = session.get(Utilisateur, lire_jeton(identifiants.credentials))
    if utilisateur is None or not utilisateur.actif:
        raise _non_authentifie("Compte introuvable ou désactivé.")
    return utilisateur


ConsultantDep = Annotated[Utilisateur, Depends(consultant_courant)]


def authentifier(session: Session, email: str, mot_de_passe: str) -> Utilisateur | None:
    utilisateur = session.scalar(
        select(Utilisateur).where(Utilisateur.email == email.strip().lower())
    )
    if utilisateur is None or not utilisateur.actif:
        # Même coût de calcul qu'un vrai compte, pour ne pas révéler quels e-mails existent.
        verifier_mot_de_passe(mot_de_passe, _EMPREINTE_FACTICE)
        return None
    if not verifier_mot_de_passe(mot_de_passe, utilisateur.mot_de_passe):
        return None
    return utilisateur


LONGUEUR_SECRET_MINIMALE = 32


def _exiger_secret(configuration: Reglages) -> None:
    """Refuse de signer ou lire un jeton avec un secret absent, d'exemple ou trop court."""
    secret = configuration.jwt_secret
    if not secret or secret == "changer-moi" or len(secret) < LONGUEUR_SECRET_MINIMALE:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "JWT_SECRET absent ou trop faible dans le .env (32 caractères au moins) : "
            "connexion impossible.",
        )


def _non_authentifie(message: str) -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, message, headers={"WWW-Authenticate": "Bearer"}
    )


def _b64(donnees: bytes) -> str:
    return base64.urlsafe_b64encode(donnees).decode().rstrip("=")


def _d64(texte: str) -> bytes:
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


_EMPREINTE_FACTICE = hacher_mot_de_passe(secrets.token_urlsafe(16))
