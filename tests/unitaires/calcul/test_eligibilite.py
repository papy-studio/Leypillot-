"""Éligibilité au CIR, au CII et à la JEI (articles 244 quater B et 44 sexies-0 A du CGI)."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

from leypilot.calcul import eligibilite
from leypilot.calcul.eligibilite import ProfilEntreprise, fin_exercice, taille

JOUR = date(2026, 12, 7)
START_UP = ProfilEntreprise(  # 12 salariés, créée en 2022, 25 % de ses charges en recherche
    effectif=12,
    chiffre_affaires=Decimal(1_500_000),
    total_bilan=Decimal(900_000),
    date_creation=date(2022, 3, 1),
    regime_reel=True,
    depenses_recherche=Decimal(300_000),
    depenses_innovation=Decimal(150_000),
    charges_deductibles=Decimal(1_200_000),
    capital_personnes_physiques=True,
    creation_nouvelle=True,
)


def resultats(profil):
    return {r.dispositif: r for r in eligibilite.tester(profil, JOUR)}


def test_une_start_up_de_recherche_est_eligible_aux_trois():
    r = resultats(START_UP)
    assert {d: e.statut for d, e in r.items()} == {
        "CIR": "eligible",
        "CII": "eligible",
        "JEI": "eligible",
    }
    assert r["CIR"].estimation == Decimal("90000.00")  # 30 % de 300 000 €
    assert r["CII"].estimation == Decimal("30000.00")  # 20 % de 150 000 €
    assert r["JEI"].voie == "a" and r["JEI"].estimation is None
    assert all(c.reference.startswith("https://") for e in r.values() for c in e.conditions)


def test_le_cii_est_plafonne_et_reserve_aux_pme():
    gros = replace(START_UP, depenses_innovation=Decimal(900_000))
    assert resultats(gros)["CII"].estimation == Decimal("80000.00")  # 20 % de 400 000 €

    eti = replace(START_UP, effectif=400, chiffre_affaires=Decimal(90_000_000))
    r = resultats(eti)
    assert r["CII"].statut == "non_eligible" and r["CII"].estimation is None
    assert r["CIR"].statut == "eligible"  # le CIR n'a pas de condition de taille


def test_une_pme_reste_pme_avec_un_petit_bilan_meme_au_dela_de_50_millions_de_ca():
    pme = replace(START_UP, chiffre_affaires=Decimal(60_000_000), total_bilan=Decimal(20_000_000))
    assert resultats(pme)["CII"].statut == "eligible"


def test_le_cii_s_arrete_fin_2027():
    assert resultats(START_UP)["CII"].statut == "eligible"
    assert {r.dispositif: r.statut for r in eligibilite.tester(START_UP, date(2028, 3, 1))}[
        "CII"
    ] == ("non_eligible")


def test_jei_trop_ancienne_ou_capital_non_detenu_par_des_personnes_physiques():
    ancienne = replace(START_UP, date_creation=date(2015, 1, 1))
    assert resultats(ancienne)["JEI"].statut == "non_eligible"
    filiale = replace(START_UP, capital_personnes_physiques=False)
    assert resultats(filiale)["JEI"].statut == "non_eligible"


def test_jei_voie_c_entre_5_et_20_pourcent_reste_a_verifier():
    croissance = replace(START_UP, depenses_recherche=Decimal(120_000))  # 10 % des charges
    jei = resultats(croissance)["JEI"]
    assert (jei.statut, jei.voie) == ("a_verifier", "c")
    assert "indicateurs de performance" in jei.conditions[2].detail


def test_jei_sous_5_pourcent_exclue_sauf_jeune_entreprise_universitaire():
    peu = replace(START_UP, depenses_recherche=Decimal(30_000))  # 2,5 %
    assert resultats(peu)["JEI"].statut == "non_eligible"
    universitaire = replace(peu, dirigee_par_chercheurs=True)
    assert (resultats(universitaire)["JEI"].statut, resultats(universitaire)["JEI"].voie) == (
        "a_verifier",
        "b",
    )


def test_un_profil_vide_est_a_verifier_jamais_eligible():
    assert {r.statut for r in eligibilite.tester(ProfilEntreprise(), JOUR)} == {"a_verifier"}


def test_sans_regime_reel_pas_de_credit_d_impot():
    r = resultats(replace(START_UP, regime_reel=False))
    assert (r["CIR"].statut, r["CII"].statut) == ("non_eligible", "non_eligible")


def test_fin_exercice_et_taille():
    assert fin_exercice("12-31", JOUR) == date(2026, 12, 31)
    assert fin_exercice("06-30", JOUR) == date(2027, 6, 30)
    assert taille(START_UP) == "PME"
    assert taille(replace(START_UP, effectif=5, chiffre_affaires=Decimal(800_000))) == "TPE"
    assert taille(ProfilEntreprise()) is None
