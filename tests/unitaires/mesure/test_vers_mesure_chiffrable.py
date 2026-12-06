"""Contrat P2 → P3 : une mesure au format du moteur de calcul."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from leypilot.mesure.graduation import Niveau
from leypilot.mesure.requetes import (
    NonChiffrable,
    VueMesure,
    valeur_numerique,
    vers_mesure_chiffrable,
)
from leypilot.mesure.schemas import Dispositif, NatureDate, StatutMesure

VUE = VueMesure(
    id=7,
    dispositif=Dispositif.CII,
    article_vise="article 244 quater B du code général des impôts",
    parametre="taux",
    ancienne_valeur="30 %",
    nouvelle_valeur="20 %",
    conditions=(),
    statut=StatutMesure.VOTEE,
    amendement_adopte=False,
    niveau=Niveau.ACTION,
    date_publication=None,
    date_entree_vigueur=date(2027, 1, 1),
    nature_date=NatureDate.CERTAINE,
    clause_entree_vigueur="à compter du 1er janvier 2027",
    jours_restants=26,
    resume="CII : le taux passe de 30 % à 20 %.",
    citation="le taux : « 30 % » est remplacé par le taux : « 20 % »",
    a_verifier=False,
    resume_en_attente=False,
    a_revoir=False,
    documents=(1, 2),
    maj_le=datetime(2026, 12, 6, tzinfo=UTC),
)


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("30 %", Decimal("0.3")),
        ("2,5 %", Decimal("0.025")),
        ("400 000 €", Decimal("400000")),
        ("400 000 euros", Decimal("400000")),
        ("8 ans", Decimal("8")),
        # Valeurs vues le 6 décembre dans les amendements réels du PLF 2027.
        ("100 millions d'euros", Decimal("100000000")),
        ("1 million", Decimal("1000000")),
        ("2,5 milliards d'euros", Decimal("2500000000")),
        ("31 décembre 2025", None),
        ("la moitié", None),
        (None, None),
    ],
)
def test_valeur_numerique(texte, attendu):
    assert valeur_numerique(texte) == attendu


def test_le_fil_rouge_part_au_moteur_avec_des_decimaux():
    mesure = vers_mesure_chiffrable(VUE)
    assert (mesure.mesure_id, mesure.dispositif, mesure.parametre) == (7, "CII", "taux")
    assert (mesure.ancienne_valeur, mesure.nouvelle_valeur) == (Decimal("0.3"), Decimal("0.2"))
    assert mesure.date_effet == date(2027, 1, 1) and mesure.date_certaine
    assert mesure.citation == VUE.citation


def test_une_date_estimee_rend_le_chiffrage_provisoire():
    assert not vers_mesure_chiffrable(replace(VUE, nature_date=NatureDate.ESTIMEE)).date_certaine


@pytest.mark.parametrize(
    ("changement", "motif"),
    [
        ({"statut": StatutMesure.ABANDONNEE}, "abandonnée"),
        ({"nouvelle_valeur": "un taux réduit"}, "non numériques"),
        ({"date_entree_vigueur": None}, "date d'entrée en vigueur"),
    ],
)
def test_ce_qui_ne_peut_pas_partir_au_moteur(changement, motif):
    with pytest.raises(NonChiffrable, match=motif):
        vers_mesure_chiffrable(replace(VUE, **changement))
