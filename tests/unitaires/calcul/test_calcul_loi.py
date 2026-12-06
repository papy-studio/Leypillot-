"""Paramètres relus dans le texte de loi collecté (fonds LEGI) et comparés au YAML."""

from datetime import date
from decimal import Decimal

from leypilot.calcul.loi import controler, lire

# Extraits de la version en vigueur (LEGIARTI000053544409, 1er janvier 2026).
ARTICLE_244_QUATER_B = (
    "I. – Les entreprises industrielles et commerciales ou agricoles imposées d'après leur "
    "bénéfice réel […] peuvent bénéficier d'un crédit d'impôt au titre des dépenses de "
    "recherche qu'elles exposent au cours de l'année. Le taux du crédit d'impôt est de 30 % "
    "pour la fraction des dépenses de recherche inférieure ou égale à 100 millions d'euros "
    "et de 5 % pour la fraction des dépenses de recherche supérieure à ce montant. Le premier "
    "de ces deux taux est porté à 50 % pour les dépenses de recherche exposées dans des "
    "exploitations situées dans un département d'outre-mer. Pour les dépenses mentionnées au "
    "k du II, le taux du crédit d'impôt est de 20 %.\n"
    "k) Jusqu'au 31 décembre 2027, les dépenses exposées par les entreprises […]\n"
    "Les dépenses mentionnées aux 1° à 6° entrent dans la base de calcul du crédit d'impôt "
    "recherche dans la limite globale de 400 000 € par an."
)
# Extrait de la version du 1er mars 2025 (LEGIARTI000051284592).
ARTICLE_44_SEXIES_0_A = (
    "1° elle est une petite ou moyenne entreprise, c'est-à-dire employant moins de 250 "
    "personnes, et qui a soit réalisé un chiffre d'affaires inférieur à 50 millions d'euros "
    "au cours de l'exercice, […] soit un total du bilan inférieur à 43 millions d'euros. […]\n"
    "2° elle est créée depuis moins de huit ans ;\n"
    "3° a. elle a réalisé des dépenses de recherche, […] représentant au moins 20 % des "
    "charges, […]"
)


def valeurs(article, texte):
    return {(v.dispositif, v.parametre): v.valeur for v in lire(article, texte)}


def test_lire_le_cir_et_le_cii_dans_le_244_quater_b():
    assert valeurs("244 quater B", ARTICLE_244_QUATER_B) == {
        ("CIR", "taux"): Decimal("0.30"),
        ("CIR", "seuil_depenses"): Decimal("100000000"),
        ("CIR", "taux_au_dela_seuil"): Decimal("0.05"),
        ("CII", "taux"): Decimal("0.20"),
        ("CII", "plafond_depenses"): Decimal("400000"),
    }


def test_lire_les_conditions_de_la_jei():
    assert valeurs("44 sexies-0 A", ARTICLE_44_SEXIES_0_A) == {
        ("JEI", "age_maximum"): Decimal("8"),
        ("JEI", "part_depenses_recherche"): Decimal("0.20"),
        ("JEI", "seuil_effectif_pme"): Decimal("250"),
        ("JEI", "seuil_ca_pme"): Decimal("50000000"),
        ("JEI", "seuil_bilan_pme"): Decimal("43000000"),
    }


def test_le_yaml_dit_ce_que_dit_la_loi_en_vigueur():
    for article, texte, jour in (
        ("244 quater B", ARTICLE_244_QUATER_B, date(2026, 1, 1)),
        ("44 sexies-0 A", ARTICLE_44_SEXIES_0_A, date(2025, 3, 1)),
    ):
        assert {(c.dispositif, c.parametre): c.etat for c in controler(article, texte, jour)} == {
            cle: "ok" for cle in valeurs(article, texte)
        }


def test_un_taux_change_par_la_loi_est_signale():
    """Le cas vu le 6 décembre : le YAML disait 30 % pour le CII, la loi 20 %."""
    texte = ARTICLE_244_QUATER_B.replace(
        "taux du crédit d'impôt est de 20 %", "taux du crédit d'impôt est de 15 %"
    )
    [cii] = [
        c
        for c in controler("244 quater B", texte, date(2026, 1, 1))
        if c.dispositif == "CII" and c.parametre == "taux"
    ]
    assert (cii.etat, cii.yaml, cii.loi) == ("écart", Decimal("0.2"), Decimal("0.15"))
    assert "15 %" in cii.citation


def test_une_phrase_reecrite_est_introuvable_et_pas_mal_lue():
    texte = ARTICLE_244_QUATER_B.replace(
        "Le taux du crédit d'impôt est de 30 %", "Le crédit d'impôt est égal à 30 %"
    )
    etats = {
        (c.dispositif, c.parametre): c.etat
        for c in controler("244 quater B", texte, date(2026, 1, 1))
    }
    assert etats[("CIR", "taux")] == "introuvable"
