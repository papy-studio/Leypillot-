from datetime import date, timedelta

import pytest
from sqlalchemy import delete, update
from sqlalchemy.exc import DatabaseError

from leypilot.api.comptes import creer_compte
from leypilot.commun.modeles.plateforme import JournalDecision

MOT_DE_PASSE = "un mot de passe solide"  # comme dans conftest.py

ACTION = {
    "action_id": 12,
    "action_libelle": "Présenter l'impact chiffré au client",
    "contexte": {"client": "Nova Composites", "mesure": "PLF 2027, article 12", "montant": -40000},
}


def decider(client, entetes, **champs):
    return client.post("/api/decisions", json={**ACTION, **champs}, headers=entetes)


def test_accepter_puis_lire_le_journal(client, entetes):
    reponse = decider(client, entetes, decision="accepter")
    assert reponse.status_code == 201
    [ligne] = client.get("/api/journal", headers=entetes).json()
    assert ligne["decision"] == "accepter"
    assert ligne["action_libelle"] == ACTION["action_libelle"]
    assert ligne["contexte"]["client"] == "Nova Composites"


def test_reporter_demande_un_motif_et_une_date_future(client, entetes):
    demain = (date.today() + timedelta(days=1)).isoformat()
    assert decider(client, entetes, decision="reporter", reporter_au=demain).status_code == 422
    assert (
        decider(client, entetes, decision="reporter", motif="J'attends le vote").status_code == 422
    )
    hier = (date.today() - timedelta(days=1)).isoformat()
    assert (
        decider(client, entetes, decision="reporter", motif="x", reporter_au=hier).status_code
        == 422
    )
    ok = decider(
        client, entetes, decision="reporter", motif="J'attends le vote", reporter_au=demain
    )
    assert ok.status_code == 201 and ok.json()["reporter_au"] == demain


def test_rejeter_demande_un_motif(client, entetes):
    assert decider(client, entetes, decision="rejeter", motif="   ").status_code == 422
    ok = decider(client, entetes, decision="rejeter", motif="Le client n'est pas concerné")
    assert ok.status_code == 201


def test_date_de_rappel_reservee_a_reporter(client, entetes):
    demain = (date.today() + timedelta(days=1)).isoformat()
    assert decider(client, entetes, decision="accepter", reporter_au=demain).status_code == 422


def test_chacun_ne_voit_que_son_journal(client, base, entetes):
    decider(client, entetes, decision="accepter")
    creer_compte(base, "autre@exemple.fr", "Autre consultant", MOT_DE_PASSE)
    jeton = client.post(
        "/api/auth/connexion", json={"email": "autre@exemple.fr", "mot_de_passe": MOT_DE_PASSE}
    ).json()["jeton"]
    assert client.get("/api/journal", headers={"Authorization": f"Bearer {jeton}"}).json() == []


def test_motifs_proposes(client, entetes):
    motifs = client.get("/api/decisions/motifs", headers=entetes).json()
    assert set(motifs) == {"reporter", "rejeter"}


def test_journal_non_modifiable(client, base, entetes):
    decider(client, entetes, decision="accepter")
    with pytest.raises(DatabaseError, match="non modifiable"):
        base.execute(update(JournalDecision).values(motif="réécrit"))
    base.rollback()
    with pytest.raises(DatabaseError, match="non modifiable"):
        base.execute(delete(JournalDecision))
    base.rollback()
    assert len(client.get("/api/journal", headers=entetes).json()) == 1
