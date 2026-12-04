"""API testée sur une base SQLite en mémoire, partagée entre les requêtes d'un test."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import leypilot.commun.modeles  # noqa: F401  (enregistre toutes les tables)
from leypilot.api.comptes import creer_compte
from leypilot.api.main import app
from leypilot.api.securite import get_session
from leypilot.commun.base import Base
from leypilot.commun.config import reglages

SECRET = "secret-de-test-assez-long-pour-hs256-0123456789"
MOT_DE_PASSE = "un mot de passe solide"


@pytest.fixture
def fabrique_sessions(monkeypatch):
    monkeypatch.setattr(reglages, "jwt_secret", SECRET)
    moteur = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(moteur)
    fabrique = sessionmaker(bind=moteur, expire_on_commit=False)

    def session_de_test():
        with fabrique() as session:
            yield session

    app.dependency_overrides[get_session] = session_de_test
    yield fabrique
    app.dependency_overrides.clear()
    moteur.dispose()


@pytest.fixture
def base(fabrique_sessions) -> Generator[Session]:
    with fabrique_sessions() as session:
        yield session


@pytest.fixture
def client(fabrique_sessions) -> TestClient:
    return TestClient(app)


@pytest.fixture
def sarah(base):
    return creer_compte(base, "Sarah.Benali@exemple.fr", "Sarah Benali", MOT_DE_PASSE)


@pytest.fixture
def entetes(client, sarah) -> dict[str, str]:
    reponse = client.post(
        "/api/auth/connexion",
        json={"email": "sarah.benali@exemple.fr", "mot_de_passe": MOT_DE_PASSE},
    )
    assert reponse.status_code == 200, reponse.text
    return {"Authorization": f"Bearer {reponse.json()['jeton']}"}
