from datetime import UTC, datetime, timedelta

import jwt
import pytest

from leypilot.api.comptes import ErreurCompte, creer_compte, desactiver_compte
from leypilot.api.securite import hacher_mot_de_passe, verifier_mot_de_passe

MOT_DE_PASSE = "un mot de passe solide"  # comme dans conftest.py
SECRET = "secret-de-test-assez-long-pour-hs256-0123456789"


def test_mot_de_passe_hache_et_sale():
    a, b = hacher_mot_de_passe("secret"), hacher_mot_de_passe("secret")
    assert a != b and "secret" not in a
    assert verifier_mot_de_passe("secret", a)
    assert not verifier_mot_de_passe("autre", a)
    assert not verifier_mot_de_passe("secret", "pas-une-empreinte")


def test_connexion_puis_profil_consultant(client, entetes):
    profil = client.get("/api/moi", headers=entetes).json()
    assert profil["email"] == "sarah.benali@exemple.fr"
    assert profil["role"] == "consultant"


@pytest.mark.parametrize(
    ("email", "mot_de_passe"),
    [("sarah.benali@exemple.fr", "mauvais mot de passe"), ("inconnu@exemple.fr", MOT_DE_PASSE)],
)
def test_connexion_refusee(client, sarah, email, mot_de_passe):
    reponse = client.post(
        "/api/auth/connexion", json={"email": email, "mot_de_passe": mot_de_passe}
    )
    assert reponse.status_code == 401
    assert reponse.json()["detail"] == "E-mail ou mot de passe incorrect."


def test_routes_protegees_sans_jeton(client):
    for route in ("/api/moi", "/api/mesures", "/api/journal", "/api/supervision/collecte"):
        assert client.get(route).status_code == 401, route


def test_jeton_expire_ou_falsifie(client, sarah):
    passe = datetime.now(UTC) - timedelta(hours=1)
    expire = jwt.encode({"sub": str(sarah.id), "exp": passe}, SECRET, algorithm="HS256")
    faux = jwt.encode(
        {"sub": str(sarah.id), "exp": passe + timedelta(days=1)}, "x" * 40, algorithm="HS256"
    )
    for jeton in (expire, faux, "n'importe quoi"):
        reponse = client.get("/api/moi", headers={"Authorization": f"Bearer {jeton}"})
        assert reponse.status_code == 401


def test_compte_desactive_ne_peut_plus_rien_faire(client, base, entetes):
    desactiver_compte(base, "sarah.benali@exemple.fr")
    assert client.get("/api/moi", headers=entetes).status_code == 401


def test_secret_faible_refuse(client, sarah, monkeypatch):
    from leypilot.commun.config import reglages

    for secret in ("", "changer-moi", "trop-court"):
        monkeypatch.setattr(reglages, "jwt_secret", secret)
        reponse = client.post(
            "/api/auth/connexion",
            json={"email": "sarah.benali@exemple.fr", "mot_de_passe": MOT_DE_PASSE},
        )
        assert reponse.status_code == 503


def test_creation_de_compte_controlee(base, sarah):
    with pytest.raises(ErreurCompte, match="existe déjà"):
        creer_compte(base, "SARAH.benali@exemple.fr", "Doublon", MOT_DE_PASSE)
    with pytest.raises(ErreurCompte, match="12 caractères"):
        creer_compte(base, "autre@exemple.fr", "Autre", "court")
    with pytest.raises(ErreurCompte, match="invalide"):
        creer_compte(base, "pas-un-email", "Autre", MOT_DE_PASSE)
