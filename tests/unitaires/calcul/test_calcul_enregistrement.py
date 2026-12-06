"""Tests de l'enregistrement en base (tables impact, calcul et regle_proposee)."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from leypilot.calcul import enregistrement
from leypilot.calcul.enregistrement import (
    calculs_actuels,
    chiffrer_et_enregistrer,
    proposer_regle,
    regles_ont_change,
    rejouer,
)
from leypilot.calcul.interface import MesureChiffrable
from leypilot.commun.modeles.calcul import Calcul, Impact, RegleProposee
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
        date_entree_vigueur=date(2025, 1, 1),
    )
    session.add(ligne)
    session.flush()
    return MesureChiffrable(**{**DONNEES["mesure"], "mesure_id": ligne.id})


def chiffrer(session, mesure, entrees=None, client_id=None):
    return chiffrer_et_enregistrer(
        session,
        CLIENT["client_id"] if client_id is None else client_id,
        entrees or CLIENT["entrees"],
        mesure,
        CLIENT["exercice"],
    )


def test_client_b_un_impact_et_deux_calculs(session, mesure):
    impact = chiffrer(session, mesure)
    assert session.query(Impact).count() == 1
    assert impact.statut_chiffrage == "ok"
    assert impact.aide_exposee == Decimal("120000.00")
    assert impact.ecart == Decimal("40000.00")
    calculs = calculs_actuels(session, impact)
    assert set(calculs) == {"loi_actuelle", "reforme"}
    assert calculs["reforme"].resultat == Decimal("80000.00")
    assert calculs["reforme"].trace["etapes"][-1]["valeur"] == "80000.00"
    assert calculs["loi_actuelle"].entrees["regles"]["taux"]["valeurs"]["2023-01-01"] == 0.3


def test_meme_calcul_pas_de_doublon(session, mesure):
    premier = chiffrer(session, mesure)
    second = chiffrer(session, mesure)
    assert premier.id == second.id
    assert session.query(Calcul).count() == 2


def test_deux_clients_au_meme_profil_ont_chacun_leur_impact(session, mesure):
    premier = chiffrer(session, mesure, client_id=101)
    second = chiffrer(session, mesure, client_id=202)
    assert premier.id != second.id
    assert (premier.client_id, second.client_id) == (101, 202)
    assert session.query(Impact).count() == 2
    assert session.query(Calcul).count() == 4


def test_profil_change_meme_impact_nouveaux_calculs(session, mesure):
    premier = chiffrer(session, mesure)
    second = chiffrer(session, mesure, entrees={**CLIENT["entrees"], "depenses_innovation": 300000})
    assert premier.id == second.id  # une seule ligne impact par (mesure, client)
    assert second.ecart == Decimal("30000.00")
    assert session.query(Calcul).count() == 4  # l'historique est gardé


def test_rejeu_donne_le_meme_resultat(session, mesure):
    impact = chiffrer(session, mesure)
    for calcul in calculs_actuels(session, impact).values():
        assert rejouer(calcul) is True


def test_profil_incomplet_est_enregistre(session, mesure):
    impact = chiffrer(session, mesure, entrees={"effectif": 40})
    assert impact.statut_chiffrage == "impossible"
    assert impact.profil_incomplet is True
    assert impact.ecart is None
    calcul = calculs_actuels(session, impact)["reforme"]
    assert calcul.trace["champs_manquants"] == ["depenses_innovation", "chiffre_affaires"]
    assert rejouer(calcul) is True


def test_profil_avec_decimal_et_date(session, mesure):
    entrees = {
        **CLIENT["entrees"],
        "depenses_innovation": Decimal("400000"),
        "date_creation": date(2015, 3, 1),
    }
    impact = chiffrer(session, mesure, entrees=entrees)
    assert impact.ecart == Decimal("40000.00")
    calcul = calculs_actuels(session, impact)["reforme"]
    assert calcul.entrees["profil"]["date_creation"] == "2015-03-01"
    assert rejouer(calcul) is True


def test_rejeu_avec_les_regles_d_origine(session, mesure, monkeypatch):
    impact = chiffrer(session, mesure)
    calcul = calculs_actuels(session, impact)["reforme"]
    regles = enregistrement.charger("CII")
    regles["plafond_depenses"]["valeurs"]["2025-01-01"] = 100000  # le YAML change ensuite
    monkeypatch.setattr("leypilot.calcul.moteur.charger", lambda dispositif: regles)
    monkeypatch.setattr(enregistrement, "empreinte_regles", lambda dispositif: "nouvelles")
    assert rejouer(calcul) is True  # on retrouve les 80 000 € d'origine
    assert regles_ont_change(calcul) is True


def test_commit_des_regles(session, mesure, monkeypatch):
    monkeypatch.setattr(enregistrement, "commit_regles", lambda dispositif: "a" * 40)
    impact = chiffrer(session, mesure)
    assert calculs_actuels(session, impact)["reforme"].commit_regles == "a" * 40


def test_commit_des_regles_sans_git(monkeypatch):
    def pas_de_git(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(enregistrement.subprocess, "run", pas_de_git)
    assert enregistrement.commit_regles("CII") is None


def test_brouillon_de_regle(session, mesure):
    regle = proposer_regle(session, mesure)
    assert regle.statut == "en_attente"
    assert regle.nouvelle_valeur == Decimal("0.20")
    assert regle.date_effet == date(2025, 1, 1)
    assert "montant" not in json.dumps(regle.brouillon_json)


def test_pas_de_brouillon_en_double(session, mesure):
    premier = proposer_regle(session, mesure)
    second = proposer_regle(session, mesure)
    assert premier.id == second.id
    assert session.query(RegleProposee).count() == 1
