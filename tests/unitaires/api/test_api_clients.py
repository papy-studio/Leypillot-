"""Ajout d'un client depuis l'écran Clients, avec son test d'éligibilité."""

from datetime import date, timedelta
from decimal import Decimal

from leypilot.calcul.clients import charger_clients_fictifs, entrees_client
from leypilot.collecte import depot
from leypilot.collecte.completude import Rapport
from leypilot.collecte.sources.base import Collecte, Source
from leypilot.commun.modeles.calcul import Impact
from leypilot.commun.modeles.client import Client, ClientDispositif
from leypilot.taches.demo import documents_demo
from leypilot.taches.suivi_mesures import suivre_mesures

NOUVEAU = {
    "raison_sociale": "  Hélio   Robotique SAS ",
    "siren": "812345678",
    "secteur_naf": "28.99B",
    "effectif": 35,
    "chiffre_affaires": 4200000,
    "total_bilan": 3100000,
    "date_creation": "2020-09-15",
    "regime_reel": True,
    "depenses_recherche": 450000,
    "depenses_innovation": 250000,
    "charges_deductibles": 3000000,
    "capital_personnes_physiques": True,
    "creation_nouvelle": True,
    "aide_jei": 60000,
}


def test_tester_l_eligibilite_sans_rien_enregistrer(client, entetes, base):
    reponse = client.post("/api/portefeuille/eligibilite", json=NOUVEAU, headers=entetes)
    assert reponse.status_code == 200, reponse.text
    statuts = {r["dispositif"]: r["statut"] for r in reponse.json()}
    assert statuts == {"CIR": "eligible", "CII": "eligible", "JEI": "a_verifier"}
    assert base.query(Client).count() == 0


def test_l_eligibilite_demande_un_jeton(client):
    assert client.post("/api/portefeuille/eligibilite", json={}).status_code == 401


def test_ajouter_un_client_au_portefeuille(client, entetes, base, sarah):
    charger_clients_fictifs(base)  # 24 clients chargés avec leur identifiant
    base.commit()

    reponse = client.post("/api/portefeuille/clients", json=NOUVEAU, headers=entetes)
    assert reponse.status_code == 201, reponse.text
    corps = reponse.json()
    assert (corps["id"], corps["code"]) == ("25", "CLI-025")

    nouveau = base.get(Client, 25)
    base.refresh(nouveau)
    assert (nouveau.raison_sociale, nouveau.consultant_id, nouveau.taille) == (
        "Hélio Robotique SAS",
        sarah.id,
        "PME",
    )
    declarations = {d.dispositif: d for d in base.query(ClientDispositif).filter_by(client_id=25)}
    assert set(declarations) == {"CIR", "CII", "JEI"}  # JEI : 15 % des charges, voie c à vérifier
    assert declarations["CII"].depenses_eligibles_eur == 250000
    assert declarations["JEI"].aide_declaree_eur == 60000
    assert entrees_client(base, nouveau, "JEI")["part_depenses_recherche"] == Decimal("0.15")

    fiche = client.get("/api/portefeuille/clients/25", headers=entetes).json()
    assert fiche["client"]["name"] == "Hélio Robotique SAS"
    assert [r["dispositif"] for r in fiche["eligibilite"]["resultats"]] == ["CIR", "CII", "JEI"]
    assert "Hélio Robotique SAS" in [
        c["name"] for c in client.get("/api/portefeuille", headers=entetes).json()["clients"]
    ]


def test_un_dispositif_exclu_n_est_pas_declare(client, entetes, base):
    eti = {
        **NOUVEAU,
        "siren": None,
        "effectif": 900,
        "chiffre_affaires": 300_000_000,
        "total_bilan": 200_000_000,
    }
    reponse = client.post("/api/portefeuille/clients", json=eti, headers=entetes)
    assert reponse.status_code == 201, reponse.text
    dispositifs = {d.dispositif for d in base.query(ClientDispositif).all()}
    assert dispositifs == {"CIR"}  # pas une PME : ni CII ni JEI


def test_les_mesures_suivies_sont_chiffrees_pour_le_nouveau_client(client, entetes, base):
    """Le client B est déjà suivi : la baisse du CII (démo) touche aussi le nouveau client."""
    aujourd_hui = date.today()
    charger_clients_fictifs(base)
    documents = documents_demo(aujourd_hui)
    depot.enregistrer_collecte(
        base, Collecte(Source.AN, "test", documents, Rapport(2, 2, []), len(documents))
    )
    suivre_mesures(base, aujourd_hui)
    base.commit()

    reponse = client.post("/api/portefeuille/clients", json=NOUVEAU, headers=entetes)
    assert reponse.status_code == 201, reponse.text
    base.expire_all()
    impact = base.query(Impact).filter_by(client_id=int(reponse.json()["id"])).one()
    assert (impact.statut_chiffrage, impact.aide_exposee, impact.ecart) == ("ok", 50000, 25000)


def test_siren_deja_suivi_et_saisie_invalide(client, entetes):
    assert (
        client.post("/api/portefeuille/clients", json=NOUVEAU, headers=entetes).status_code == 201
    )
    assert (
        client.post("/api/portefeuille/clients", json=NOUVEAU, headers=entetes).status_code == 409
    )
    demain = (date.today() + timedelta(days=1)).isoformat()
    for invalide in (
        {**NOUVEAU, "siren": "123"},
        {**NOUVEAU, "siren": None, "date_creation": demain},
        {**NOUVEAU, "siren": None, "effectif": -1},
        {**NOUVEAU, "siren": None, "raison_sociale": ""},
    ):
        assert (
            client.post("/api/portefeuille/clients", json=invalide, headers=entetes).status_code
            == 422
        )
