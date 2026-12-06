"""CIR et JEI dans le moteur, avec les paramètres lus dans la loi (LEGI)."""

from datetime import date
from decimal import Decimal

from leypilot.calcul.interface import MesureChiffrable
from leypilot.calcul.moteur import age_en_annees, simuler_mesure
from leypilot.calcul.parametres import charger

LEGI = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000053544409"


def mesure(dispositif, parametre, ancienne, nouvelle, effet=date(2028, 1, 1)):
    return MesureChiffrable(
        mesure_id=1,
        dispositif=dispositif,
        parametre=parametre,
        ancienne_valeur=Decimal(ancienne),
        nouvelle_valeur=Decimal(nouvelle),
        date_effet=effet,
        citation="passage cité",
    )


# ------------------------------------------------------------------ CIR


def test_cir_sous_le_seuil_de_100_millions():
    """Jade Systèmes (CLI-003) : 1 220 000 € de dépenses, le taux passe de 30 % à 25 %."""
    resultat = simuler_mesure(
        3, {"depenses_recherche": 1220000}, mesure("CIR", "taux", "0.30", "0.25"), 2028
    )

    assert resultat.statut == "ok", resultat.motif
    assert (resultat.aide_loi_actuelle, resultat.aide_reforme, resultat.ecart) == (
        Decimal("366000.00"),
        Decimal("305000.00"),
        Decimal("61000.00"),
    )
    assert resultat.trace_reforme[-1].libelle == "Crédit d'impôt recherche"
    assert resultat.trace_reforme[2].source.startswith("https://www.legifrance.gouv.fr/")


def test_cir_au_dela_du_seuil_le_taux_de_5_pourcent():
    resultat = simuler_mesure(
        9, {"depenses_recherche": 150_000_000}, mesure("CIR", "taux", "0.30", "0.25"), 2028
    )

    # 30 % de 100 M€ + 5 % de 50 M€, puis 25 % de 100 M€ + 5 % de 50 M€.
    assert resultat.aide_loi_actuelle == Decimal("32500000.00")
    assert resultat.aide_reforme == Decimal("27500000.00")
    assert "Taux au-delà du seuil" in [e.libelle for e in resultat.trace_reforme]


def test_cir_baisse_du_seuil():
    resultat = simuler_mesure(
        9,
        {"depenses_recherche": 150_000_000},
        mesure("CIR", "seuil_depenses", "100000000", "50000000"),
        2028,
    )
    # 30 % de 50 M€ + 5 % de 100 M€ = 20 M€, contre 32,5 M€.
    assert resultat.ecart == Decimal("12500000.00")


def test_cir_sans_depenses_profil_incomplet():
    resultat = simuler_mesure(3, {}, mesure("CIR", "taux", "0.30", "0.25"), 2028)
    assert (resultat.statut, resultat.champs_manquants) == ("impossible", ["depenses_recherche"])


def test_cir_le_yaml_dit_ce_que_dit_la_loi():
    regles = charger("CIR")
    assert regles["taux"]["reference"].startswith("https://www.legifrance.gouv.fr/")
    for nom in ("taux", "seuil_depenses", "taux_au_dela_seuil"):
        assert nom in regles


# ------------------------------------------------------------------ JEI

BASTIDE = {  # CLI-017, Bastide Labs : créée le 3 mai 2021, 9 salariés
    "aide_declaree": Decimal("133147.43"),
    "date_creation": date(2021, 5, 3),
    "effectif": 9,
    "chiffre_affaires": Decimal("1616000"),
    "total_bilan": Decimal("1230000"),
    "part_depenses_recherche": None,
}


def test_age_en_annees_revolues():
    assert age_en_annees(date(2021, 5, 3), date(2028, 5, 2)) == 6
    assert age_en_annees(date(2021, 5, 3), date(2028, 5, 3)) == 7


def test_jei_garde_son_aide_si_elle_remplit_les_conditions():
    regles = charger("JEI")
    age = regles["age_maximum"]["valeurs"]
    limite = max(age.items())[1]
    resultat = simuler_mesure(
        17, BASTIDE, mesure("JEI", "age_maximum", str(limite), str(limite + 3)), 2028
    )
    assert resultat.statut == "ok", resultat.motif
    assert resultat.aide_loi_actuelle == resultat.aide_reforme == Decimal("133147.43")
    assert resultat.ecart == 0


def test_jei_perd_son_aide_si_la_limite_d_age_baisse():
    regles = charger("JEI")
    limite = max(regles["age_maximum"]["valeurs"].items())[1]
    # En 2028, Bastide Labs a 7 ans révolus au 31 décembre : une limite à 5 ans l'exclut.
    resultat = simuler_mesure(17, BASTIDE, mesure("JEI", "age_maximum", str(limite), "5"), 2028)
    assert resultat.statut == "ok", resultat.motif
    assert resultat.aide_reforme == 0
    assert resultat.ecart == Decimal("133147.43")
    assert resultat.trace_reforme[-1].libelle == "Aide JEI conservée"


def test_jei_mesure_sur_la_part_de_recherche_demande_la_donnee():
    regles = charger("JEI")
    part = max(regles["part_depenses_recherche"]["valeurs"].items())[1]
    resultat = simuler_mesure(
        17, BASTIDE, mesure("JEI", "part_depenses_recherche", str(part), "0.30"), 2028
    )
    assert resultat.statut == "impossible"
    assert resultat.champs_manquants == ["part_depenses_recherche"]

    renseigne = {**BASTIDE, "part_depenses_recherche": Decimal("0.25")}
    resultat = simuler_mesure(
        17, renseigne, mesure("JEI", "part_depenses_recherche", str(part), "0.30"), 2028
    )
    assert resultat.statut == "ok" and resultat.ecart == Decimal("133147.43")


# ------------------------------------------------------------------ nom du paramètre


def test_le_montant_de_100_millions_est_le_seuil_du_cir():
    """Amendement réel du PLF 2027 au Sénat : « le montant : 100 millions d'euros » est
    remplacé par « 50 millions d'euros ». Le lot 1 l'appelle « montant »."""
    resultat = simuler_mesure(
        9,
        {"depenses_recherche": 150_000_000},
        mesure("CIR", "montant", "100000000", "50000000"),
        2028,
    )
    assert resultat.statut == "ok", resultat.motif
    assert resultat.ecart == Decimal("12500000.00")


def test_le_taux_de_20_pourcent_de_la_jei_est_la_part_de_recherche():
    """Amendement réel : « le taux : 20 % → 15 % » à l'article 44 sexies-0 A."""
    renseigne = {**BASTIDE, "part_depenses_recherche": Decimal("0.18")}
    resultat = simuler_mesure(17, renseigne, mesure("JEI", "taux", "0.20", "0.15"), 2028)
    assert resultat.statut == "ok", resultat.motif
    # 18 % de dépenses de recherche : exclue à 20 %, éligible à 15 %.
    assert (resultat.aide_loi_actuelle, resultat.aide_reforme) == (
        Decimal("0.00"),
        Decimal("133147.43"),
    )


def test_un_taux_qui_n_est_pas_dans_la_loi_reste_a_verifier():
    """Amendement réel : « le taux : 43 % → 40 % » vise le forfait de fonctionnement,
    pas le taux du CIR. Aucun paramètre ne vaut 43 % : on ne devine pas."""
    resultat = simuler_mesure(
        3, {"depenses_recherche": 1220000}, mesure("CIR", "taux", "0.43", "0.40"), 2028
    )
    assert resultat.statut == "a_verifier"


def test_un_parametre_inconnu_sans_valeur_correspondante_reste_impossible():
    resultat = simuler_mesure(
        3, {"depenses_recherche": 1220000}, mesure("CIR", "année", "2024", "2027"), 2028
    )
    assert resultat.statut == "impossible" and "Paramètre inconnu" in (resultat.motif or "")
