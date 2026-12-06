"""Tests du profil client (S4) : clients fictifs, entrées du moteur."""

from datetime import date
from decimal import Decimal

from leypilot.calcul.clients import charger_clients_fictifs, clients_concernes, entrees_client
from leypilot.calcul.interface import MesureChiffrable
from leypilot.calcul.moteur import simuler_mesure
from leypilot.commun.modeles.client import Client, ClientDispositif

MESURE_CII = MesureChiffrable(
    mesure_id=1,
    dispositif="CII",
    parametre="taux",
    ancienne_valeur=Decimal("0.30"),
    nouvelle_valeur=Decimal("0.20"),
    date_effet=date(2025, 1, 1),  # loi de finances pour 2025
    citation="le taux : « 30 % » est remplacé par le taux : « 20 % »",
)


def client_b(session):
    charger_clients_fictifs(session)
    return session.query(Client).filter_by(code="CLI-B").one()


def test_les_24_clients_fictifs_sont_charges(session):
    clients = charger_clients_fictifs(session)
    assert len(clients) == 24
    assert session.query(ClientDispositif).count() >= 24


def test_charger_deux_fois_ne_cree_pas_de_doublon(session):
    charger_clients_fictifs(session)
    charger_clients_fictifs(session)
    assert session.query(Client).count() == 24


def test_profil_complet_calcule_par_la_base(session):
    charger_clients_fictifs(session)
    session.expire_all()
    assert session.query(Client).filter_by(code="CLI-B").one().profil_complet is True
    assert session.query(Client).filter_by(code="CLI-010").one().profil_complet is False


def test_client_b_entrees_du_moteur(session):
    client = client_b(session)
    entrees = entrees_client(session, client, "CII")
    assert entrees["depenses_innovation"] == Decimal("400000")
    assert entrees["effectif"] == 48


def test_client_b_perd_40000_euros(session):
    client = client_b(session)
    resultat = simuler_mesure(client.id, entrees_client(session, client, "CII"), MESURE_CII, 2025)
    assert resultat.statut == "ok"
    assert resultat.ecart == Decimal("40000.00")


def test_clients_concernes_par_le_cii(session):
    charger_clients_fictifs(session)
    codes = [c.code for c in clients_concernes(session, "CII")]
    assert "CLI-B" in codes
    assert "CLI-002" not in codes  # ce client ne déclare que du CIR
