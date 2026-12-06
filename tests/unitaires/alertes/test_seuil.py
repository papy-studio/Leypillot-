from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest

from leypilot.alertes.modeles import ExpositionClient, MesureEntrante, ParametresConsultant
from leypilot.alertes.seuil import (
    PROXIMITE_DATE_INCONNUE,
    ampleur,
    calculer_score,
    determiner_niveau,
    proximite,
    valeur_numerique,
)

AUJ = date(2026, 11, 28)


def mesure(**kw) -> MesureEntrante:
    base: dict[str, Any] = dict(
        id=1,
        dispositif="CII",
        parametre="taux",
        ancienne_valeur="30 %",
        nouvelle_valeur="20 %",
        statut="votee",
        date_entree_vigueur=AUJ + timedelta(days=42),
    )
    base.update(kw)
    return MesureEntrante(**base)


def expo(aide, cid=1, client_id=1, mesure_id=1) -> ExpositionClient:
    return ExpositionClient(
        consultant_id=cid,
        mesure_id=mesure_id,
        client_id=client_id,
        raison_sociale="X",
        aide_exposee_eur=Decimal(aide),
    )


@pytest.mark.parametrize(
    "brut, attendu",
    [
        ("30 %", 0.30),
        ("20%", 0.20),
        ("0,3", 0.3),
        (400000, 400000.0),
        ("100 000 €", 100000.0),
        ("moins de 8 ans", 8.0),
        (None, None),
        ("supprimé", None),
    ],
)
def test_valeur_numerique(brut, attendu):
    assert valeur_numerique(brut) == (pytest.approx(attendu) if attendu is not None else None)


def test_ampleur_baisse_taux_cii():
    assert ampleur(mesure()) == pytest.approx(1 / 3)


def test_ampleur_parametre_abroge_est_maximale():
    assert ampleur(mesure(nouvelle_valeur=None)) == 1.0


def test_ampleur_texte_non_numerique():
    assert ampleur(mesure(ancienne_valeur="PME", nouvelle_valeur="PME et ETI")) == 0.5


def test_proximite():
    assert proximite(None) == PROXIMITE_DATE_INCONNUE
    assert proximite(0) == 1.0
    assert proximite(-10) == 1.0
    assert proximite(90) == pytest.approx(0.5)
    assert proximite(400) == 0.0


def test_score_borne_et_explicable():
    score, detail = calculer_score(
        mesure(), [expo(120000)], ParametresConsultant(consultant_id=1), AUJ
    )
    assert 0 <= score <= 100
    assert set(detail["composantes"]) == {"statut", "ampleur", "exposition", "proximite"}
    assert detail["aide_exposee_totale_eur"] == "120000"


def test_score_monte_avec_l_avancement_du_texte():
    p = ParametresConsultant(consultant_id=1)
    s_depose, _ = calculer_score(mesure(statut="proposee"), [expo(120000)], p, AUJ)
    s_vote, _ = calculer_score(mesure(), [expo(120000)], p, AUJ)
    s_jo, _ = calculer_score(mesure(statut="publiee"), [expo(120000)], p, AUJ)
    assert s_depose < s_vote < s_jo


def test_montant_reference_du_consultant_change_le_score():
    petit = ParametresConsultant(consultant_id=1, montant_reference_eur=Decimal("1000000"))
    grand = ParametresConsultant(consultant_id=1, montant_reference_eur=Decimal("50000"))
    assert (
        calculer_score(mesure(), [expo(60000)], petit, AUJ)[0]
        < calculer_score(mesure(), [expo(60000)], grand, AUJ)[0]
    )


def test_urgent_si_vote_gros_montant_et_proche():
    niveau, _ = determiner_niveau(
        mesure(), [expo(120000)], ParametresConsultant(consultant_id=1), AUJ
    )
    assert niveau == "urgent"


@pytest.mark.parametrize(
    "kw, aide",
    [
        ({"statut": "proposee"}, 120000),  # non voté
        ({}, 10000),  # montant trop faible
        ({"date_entree_vigueur": AUJ + timedelta(days=200)}, 120000),  # trop loin
        ({"date_entree_vigueur": None}, 120000),  # date inconnue
    ],
)
def test_information_sinon(kw, aide):
    niveau, raisons = determiner_niveau(
        mesure(**kw), [expo(aide)], ParametresConsultant(consultant_id=1), AUJ
    )
    assert niveau == "information"
    assert raisons


def test_seuil_urgence_reglable_par_le_consultant():
    exigeant = ParametresConsultant(consultant_id=1, seuil_urgence_eur=Decimal("200000"))
    assert determiner_niveau(mesure(), [expo(120000)], exigeant, AUJ)[0] == "information"


def test_parametres_invalides_refuses():
    with pytest.raises(ValueError):
        ParametresConsultant(consultant_id=1, seuil_score=150)
    with pytest.raises(ValueError):
        ParametresConsultant(consultant_id=1, dispositifs_suivis=["CICE"])  # type: ignore[list-item]  # pyright: ignore[reportArgumentType]
