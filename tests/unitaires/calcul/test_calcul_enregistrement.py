"""Tests de l'enregistrement en base (tables calcul et regle_proposee)."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from leypilot.calcul import enregistrement
from leypilot.calcul.enregistrement import (
    chiffrer_et_enregistrer,
    proposer_regle,
    regles_ont_change,
    rejouer,
)
from leypilot.calcul.interface import MesureChiffrable
from leypilot.commun.modeles.calcul import Calcul, RegleProposee
from leypilot.commun.modeles.mesure import Mesure
from leypilot.mesure.schemas import Dispositif, StatutMesure

FICHIER = Path(__file__).parents[3] / "donnees_exemple" / "lot3_client_b.json"
DONNEES = json.loads(FICHIER.read_text(encoding="utf-8"))
CLIENT = DONNEES["client"]


@pytest.fixture
def mesure(session):
    """La mesure du client B, enregistrée comme le ferait P2, au format du moteur."""
    ligne = Mesure(
        dispositif=Dispositif.CII,
        article_vise="CGI, art. 244 quater B, II, k",
        parametre="taux",
        statut=StatutMesure.PUBLIEE,
        date_entree_vigueur=date(2026, 1, 1),
    )
    session.add(ligne)
    session.flush()
    return MesureChiffrable(**{**DONNEES["mesure"], "mesure_id": ligne.id})


def chiffrer(session, mesure, entrees=None):
    return chiffrer_et_enregistrer(
        session, CLIENT["client_id"], entrees or CLIENT["entrees"], mesure, CLIENT["exercice"]
    )


def test_client_b_une_ligne_dans_calcul(session, mesure):
    calcul = chiffrer(session, mesure)
    assert session.query(Calcul).count() == 1
    assert calcul.statut == "ok"
    assert calcul.ecart == Decimal("40000.00")
    assert calcul.trace_json["reforme"][-1]["valeur"] == "80000.00"
    assert len(calcul.empreinte_regles) == 64


def test_meme_calcul_pas_de_doublon(session, mesure):
    premier = chiffrer(session, mesure)
    second = chiffrer(session, mesure)
    assert premier.id == second.id
    assert session.query(Calcul).count() == 1


def test_rejeu_donne_le_meme_resultat(session, mesure):
    calcul = chiffrer(session, mesure)
    assert rejouer(calcul) is True


def test_profil_incomplet_est_enregistre(session, mesure):
    calcul = chiffrer(session, mesure, entrees={"effectif": 40})
    assert calcul.statut == "impossible"
    assert calcul.ecart is None
    assert calcul.champs_manquants == ["depenses_innovation", "chiffre_affaires"]


def test_brouillon_de_regle(session, mesure):
    regle = proposer_regle(session, mesure)
    assert regle.statut == "en_attente"
    assert regle.nouvelle_valeur == Decimal("0.20")
    assert regle.date_effet == date(2026, 1, 1)
    assert "montant" not in json.dumps(regle.brouillon_json)


def test_deux_clients_au_meme_profil_ont_chacun_leur_ligne(session, mesure):
    premier = chiffrer_et_enregistrer(session, 101, CLIENT["entrees"], mesure, 2026)
    second = chiffrer_et_enregistrer(session, 202, CLIENT["entrees"], mesure, 2026)
    assert premier.id != second.id
    assert (premier.client_id, second.client_id) == (101, 202)
    assert session.query(Calcul).count() == 2


def test_profil_avec_decimal_et_date(session, mesure):
    entrees = {
        **CLIENT["entrees"],
        "depenses_innovation": Decimal("400000"),
        "date_creation": date(2015, 3, 1),
    }
    calcul = chiffrer(session, mesure, entrees=entrees)
    assert calcul.ecart == Decimal("40000.00")
    assert calcul.entrees_json["date_creation"] == "2015-03-01"
    assert rejouer(calcul) is True


def test_rejeu_avec_les_regles_d_origine(session, mesure, monkeypatch):
    calcul = chiffrer(session, mesure)
    regles = enregistrement.charger("CII")
    regles["plafond_depenses"]["valeurs"]["2026-01-01"] = 100000  # le YAML change ensuite
    monkeypatch.setattr("leypilot.calcul.moteur.charger", lambda dispositif: regles)
    monkeypatch.setattr(enregistrement, "empreinte_regles", lambda dispositif: "nouvelles")
    assert rejouer(calcul) is True  # on retrouve les 40 000 € d'origine
    assert regles_ont_change(calcul) is True


def test_pas_de_brouillon_en_double(session, mesure):
    premier = proposer_regle(session, mesure)
    second = proposer_regle(session, mesure)
    assert premier.id == second.id
    assert session.query(RegleProposee).count() == 1
