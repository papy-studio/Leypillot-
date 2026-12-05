import json
from types import SimpleNamespace

from py_vapid import Vapid
from pywebpush import WebPushException
from sqlalchemy import select

from leypilot.api.push import envoyer_notification, generer_cles, notification_urgente
from leypilot.commun.config import Reglages
from leypilot.commun.modeles.plateforme import AbonnementPush

ABONNEMENT = {
    "endpoint": "https://push.exemple.org/abc",
    "keys": {"p256dh": "cle-publique-du-navigateur", "auth": "secret-auth"},
}


def test_cle_publique_absente(client):
    assert client.get("/api/push/cle-publique").status_code == 503


def test_abonnement_puis_desabonnement(client, base, entetes):
    assert client.post("/api/push/abonnements", json=ABONNEMENT, headers=entetes).status_code == 204
    # Un second envoi du même navigateur met l'abonnement à jour sans doublon.
    client.post("/api/push/abonnements", json=ABONNEMENT, headers=entetes)
    assert len(base.scalars(select(AbonnementPush)).all()) == 1
    client.post(
        "/api/push/desabonnement", json={"endpoint": ABONNEMENT["endpoint"]}, headers=entetes
    )
    base.expire_all()
    assert base.scalars(select(AbonnementPush)).all() == []


def test_endpoint_https_obligatoire(client, entetes):
    faux = {**ABONNEMENT, "endpoint": "http://push.exemple.org/abc"}
    assert client.post("/api/push/abonnements", json=faux, headers=entetes).status_code == 422


def test_cles_vapid_utilisables():
    publique, privee = generer_cles()
    assert len(publique) == 87  # point P-256 non compressé, 65 octets
    Vapid.from_string(privee)  # pywebpush sait relire la clé privée


def test_notification_urgente_client_b():
    n = notification_urgente("Nova Composites", -40000, 6, alerte_id=1)
    assert n.titre == "Alerte urgente : Nova Composites"
    assert n.corps == "40 000 € en jeu, échéance dans 6 semaines."
    assert json.loads(n.charge())["etiquette"] == "alerte-1"


def test_envoi_et_abonnement_expire(client, base, entetes, sarah):
    client.post("/api/push/abonnements", json=ABONNEMENT, headers=entetes)
    publique, privee = generer_cles()
    configuration = Reglages(vapid_public_key=publique, vapid_private_key=privee)
    envois = []
    n = notification_urgente("Nova Composites", -40000, 6, alerte_id=1)

    def envoyeur(**kwargs):
        envois.append(kwargs)

    assert (
        envoyer_notification(base, sarah.id, n, configuration=configuration, envoyeur=envoyeur) == 1
    )
    assert envois[0]["subscription_info"]["endpoint"] == ABONNEMENT["endpoint"]

    def expire(**kwargs):
        raise WebPushException("parti", response=SimpleNamespace(status_code=410))

    assert (
        envoyer_notification(base, sarah.id, n, configuration=configuration, envoyeur=expire) == 0
    )
    assert base.scalars(select(AbonnementPush)).all() == []


def test_sans_cles_vapid_rien_n_est_envoye(base, sarah):
    n = notification_urgente("Nova Composites", None, None, alerte_id=2)
    assert n.corps == "Une mesure touche ce client."
    assert envoyer_notification(base, sarah.id, n, configuration=Reglages()) == 0
