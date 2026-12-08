"""Éligibilité d'une entreprise au CIR, au CII et au statut de JEI (lot 3).

Conditions relues dans les articles en vigueur du code général des impôts, tels que la
collecte les récupère (fonds LEGI de la DILA) :

- **CIR et CII**, article 244 quater B (LEGIARTI000053544409, version du 1er janvier
  2026). CIR : I, premier alinéa ; dépenses au II, a à i. CII : II, k (PME au sens de
  l'annexe I du règlement (UE) n° 651/2014, dépenses exposées jusqu'au 31 décembre 2027,
  plafond de 400 000 €) ;
- **JEI**, article 44 sexies-0 A (LEGIARTI000053543750, version du 21 février 2026) :
  1° PME, 2° moins de huit ans, 3° recherche (voies a, b, c, d), 4° capital, 5° création
  nouvelle.

Les taux, seuils et plafonds viennent des fichiers YAML du moteur (une valeur, une
source, une date) : ce module ne les recopie pas. Les estimations utilisent les mêmes
formules que le chiffrage des mesures (``moteur.FORMULES``).

Ce que l'outil ne peut pas vérifier seul (nature des travaux, nouveauté du produit, liens
avec d'autres sociétés) est rendu comme « à confirmer » : l'éligibilité est un premier
tri pour le consultant, pas un avis fiscal.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal

from leypilot.calcul.moteur import (
    FORMULES,
    age_en_annees,
    est_pme,
)
from leypilot.calcul.parametres import charger, valeur_a_date

Etat = Literal["oui", "non", "inconnu"]
Statut = Literal["eligible", "non_eligible", "a_verifier"]

ART_244_QUATER_B = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000053544409"
ART_44_SEXIES_0_A = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000053543750"
REGLEMENT_PME = "https://eur-lex.europa.eu/eli/reg/2014/651/oj"
FIN_DU_CII = date(2027, 12, 31)  # « Jusqu'au 31 décembre 2027 » (244 quater B, II, k)
# 3° c du 44 sexies-0 A : dépenses de recherche « entre 5 et 20 % des charges » (version du
# 21 février 2026). Le plafond de la fourchette est la part du 3° a, lue dans le YAML.
PART_MINIMALE_VOIE_C = Decimal("0.05")


@dataclass(frozen=True)
class ProfilEntreprise:
    """Ce que le consultant saisit pour tester l'éligibilité (None : pas renseigné)."""

    effectif: int | None = None
    chiffre_affaires: Decimal | None = None
    total_bilan: Decimal | None = None
    date_creation: date | None = None
    cloture_exercice: str = "12-31"  # MM-JJ
    regime_reel: bool | None = None  # entreprise industrielle, commerciale ou agricole au réel
    depenses_recherche: Decimal | None = None
    depenses_innovation: Decimal | None = None
    charges_deductibles: Decimal | None = None
    capital_personnes_physiques: bool | None = None
    creation_nouvelle: bool | None = None
    dirigee_par_chercheurs: bool | None = None

    @property
    def part_recherche(self) -> Decimal | None:
        if self.depenses_recherche is None or not self.charges_deductibles:
            return None
        return Decimal(self.depenses_recherche) / Decimal(self.charges_deductibles)


@dataclass(frozen=True)
class Condition:
    libelle: str
    etat: Etat
    detail: str
    reference: str


@dataclass(frozen=True)
class Eligibilite:
    dispositif: str
    nom: str
    statut: Statut
    conditions: list[Condition]
    a_confirmer: list[str] = field(default_factory=list)
    estimation: Decimal | None = None  # aide estimée sur un an, en euros
    estimation_libelle: str | None = None
    voie: str | None = None  # JEI : voie du 3° retenue


def fin_exercice(cloture: str, jour: date) -> date:
    """Prochaine clôture (ou celle du jour) : c'est à cette date que la loi s'apprécie."""
    mois, quantieme = (int(x) for x in (cloture or "12-31").split("-"))
    try:
        fin = date(jour.year, mois, quantieme)
    except ValueError:  # 29 février d'une année non bissextile
        fin = date(jour.year, mois, 28)
    return fin if fin >= jour else fin.replace(year=jour.year + 1)


def _parametres(dispositif: str, jour: date) -> tuple[dict, dict]:
    regles = charger(dispositif)
    valeurs = {nom: valeur_a_date(p["valeurs"], jour) for nom, p in regles.items()}
    sources = {nom: p.get("reference", "") for nom, p in regles.items()}
    return valeurs, sources


def _statut(conditions: list[Condition]) -> Statut:
    etats = {c.etat for c in conditions}
    if "non" in etats:
        return "non_eligible"
    return "eligible" if etats == {"oui"} else "a_verifier"


def _oui_non(valeur: bool | None) -> Etat:
    return "inconnu" if valeur is None else ("oui" if valeur else "non")


def _euros(montant: Decimal | int | None) -> str:
    if montant is None:
        return "non renseigné"
    return f"{Decimal(montant):,.0f} €".replace(",", " ")


def _pct(part: Decimal) -> str:
    return f"{(part * 100).normalize():f} %"


def _entrees(profil: ProfilEntreprise) -> dict:
    return {
        "effectif": profil.effectif,
        "chiffre_affaires": profil.chiffre_affaires,
        "total_bilan": profil.total_bilan,
    }


def _taille_connue(profil: ProfilEntreprise) -> bool:
    return profil.effectif is not None and (
        profil.chiffre_affaires is not None or profil.total_bilan is not None
    )


def _pme(profil: ProfilEntreprise, p: dict, reference: str, libelle: str) -> Condition:
    seuils = (
        f"moins de {p['seuil_effectif_pme']:.0f} personnes, et chiffre d'affaires inférieur à "
        f"{_euros(p['seuil_ca_pme'])} ou total du bilan inférieur à {_euros(p['seuil_bilan_pme'])}"
    )
    if not _taille_connue(profil):
        return Condition(
            libelle, "inconnu", f"Effectif et chiffres à renseigner ({seuils}).", reference
        )
    entrees = {**_entrees(profil), "chiffre_affaires": profil.chiffre_affaires or 10**15}
    pme = est_pme(entrees, p)
    detail = (
        f"{profil.effectif} personnes, CA {_euros(profil.chiffre_affaires)}, "
        f"bilan {_euros(profil.total_bilan)} : {'PME' if pme else 'pas une PME'} ({seuils})."
    )
    return Condition(libelle, "oui" if pme else "non", detail, reference)


def _regime_reel(profil: ProfilEntreprise) -> Condition:
    return Condition(
        "Entreprise industrielle, commerciale ou agricole imposée d'après son bénéfice réel",
        _oui_non(profil.regime_reel),
        {
            True: "Déclaré par le consultant.",
            False: "Le crédit d'impôt est réservé aux entreprises imposées au réel (ou exonérées "
            "au titre des articles 44 sexies à 44 septdecies).",
            None: "À renseigner : régime d'imposition de l'entreprise.",
        }[profil.regime_reel],
        ART_244_QUATER_B,
    )


def _depenses(montant: Decimal | None, libelle: str, quoi: str) -> Condition:
    if montant is None:
        return Condition(
            libelle, "inconnu", f"À renseigner : {quoi} de l'exercice.", ART_244_QUATER_B
        )
    if montant <= 0:
        return Condition(libelle, "non", f"Aucune {quoi.split()[0]} déclarée.", ART_244_QUATER_B)
    return Condition(libelle, "oui", f"{_euros(montant)} déclarés.", ART_244_QUATER_B)


def eligibilite_cir(profil: ProfilEntreprise, jour: date) -> Eligibilite:
    fin = fin_exercice(profil.cloture_exercice, jour)
    p, sources = _parametres("CIR", fin)
    conditions = [
        _regime_reel(profil),
        _depenses(
            profil.depenses_recherche,
            "Dépenses de recherche (II, a à i)",
            "dépenses de recherche",
        ),
    ]
    statut = _statut(conditions)
    estimation = None
    if statut != "non_eligible" and profil.depenses_recherche:
        estimation, _ = FORMULES["CIR"](
            {"depenses_recherche": profil.depenses_recherche}, p, sources
        )
    return Eligibilite(
        "CIR",
        "Crédit d'impôt recherche",
        statut,
        conditions,
        a_confirmer=[
            "Les travaux relèvent de la recherche fondamentale, de la recherche appliquée ou du "
            "développement expérimental (état de l'art, incertitude scientifique ou technique).",
            "Les opérations sont localisées dans l'Union européenne ou l'Espace économique "
            "européen, et les dépenses sont retenues pour le résultat imposable.",
            "Les subventions publiques reçues pour ces travaux sont déduites de la base (III).",
        ],
        estimation=estimation,
        estimation_libelle=(
            f"{_pct(p['taux'])} jusqu'à {_euros(p['seuil_depenses'])} de dépenses, "
            f"{_pct(p['taux_au_dela_seuil'])} au-delà (hors outre-mer)"
        ),
    )


def eligibilite_cii(profil: ProfilEntreprise, jour: date) -> Eligibilite:
    fin = fin_exercice(profil.cloture_exercice, jour)
    p, sources = _parametres("CII", fin)
    conditions = [
        _pme(profil, p, REGLEMENT_PME, "PME au sens de l'annexe I du règlement (UE) n° 651/2014"),
        _regime_reel(profil),
        _depenses(
            profil.depenses_innovation,
            "Dépenses d'innovation : prototypes ou installations pilotes de nouveaux "
            "produits (II, k)",
            "dépenses d'innovation",
        ),
        Condition(
            "Dépenses exposées jusqu'au 31 décembre 2027",
            "oui" if fin <= FIN_DU_CII else "non",
            f"Exercice clos le {fin:%d/%m/%Y}."
            + ("" if fin <= FIN_DU_CII else " Le k du II ne s'applique plus après 2027."),
            ART_244_QUATER_B,
        ),
    ]
    statut = _statut(conditions)
    estimation = None
    if statut != "non_eligible" and profil.depenses_innovation:
        estimation, _ = FORMULES["CII"](
            {"depenses_innovation": profil.depenses_innovation}, p, sources
        )
    return Eligibilite(
        "CII",
        "Crédit d'impôt innovation",
        statut,
        conditions,
        a_confirmer=[
            "Le produit est nouveau : pas encore mis sur le marché, et supérieur aux produits "
            "existants (technique, écoconception, ergonomie ou fonctionnalités).",
            "Les seuils de PME s'apprécient avec les entreprises liées et partenaires "
            "(groupe) : l'effectif et les chiffres saisis doivent les inclure.",
        ],
        estimation=estimation,
        estimation_libelle=(
            f"{_pct(p['taux'])} des dépenses, retenues dans la limite de "
            f"{_euros(p['plafond_depenses'])} par an (hors outre-mer et Corse)"
        ),
    )


def _recherche_jei(
    profil: ProfilEntreprise, part_minimale: Decimal
) -> tuple[Condition, str | None]:
    libelle = "Activité de recherche (3°)"
    part = profil.part_recherche
    if part is not None and part >= part_minimale:
        return (
            Condition(
                libelle,
                "oui",
                f"Dépenses de recherche : {_pct(round(part, 4))} des charges déductibles, au moins "
                f"{_pct(part_minimale)} exigés (voie a).",
                ART_44_SEXIES_0_A,
            ),
            "a",
        )
    if profil.dirigee_par_chercheurs:
        return (
            Condition(
                libelle,
                "inconnu",
                "Voie b (jeune entreprise universitaire) : dirigée ou détenue à 10 % au moins par "
                "des étudiants, jeunes diplômés de master ou de doctorat, enseignants ou "
                "chercheurs, et convention de valorisation avec leur établissement à vérifier.",
                ART_44_SEXIES_0_A,
            ),
            "b",
        )
    if part is not None and part >= PART_MINIMALE_VOIE_C:
        return (
            Condition(
                libelle,
                "inconnu",
                f"Dépenses de recherche : {_pct(round(part, 4))} des charges, entre "
                f"{_pct(PART_MINIMALE_VOIE_C)} et {_pct(part_minimale)} : voie c (jeune "
                "entreprise de croissance), sous réserve des indicateurs de performance "
                "économique fixés par décret.",
                ART_44_SEXIES_0_A,
            ),
            "c",
        )
    if part is None:
        return (
            Condition(
                libelle,
                "inconnu",
                "À renseigner : dépenses de recherche et total des charges déductibles de "
                f"l'exercice (au moins {_pct(part_minimale)} des charges pour la voie a).",
                ART_44_SEXIES_0_A,
            ),
            None,
        )
    return (
        Condition(
            libelle,
            "non",
            f"Dépenses de recherche : {_pct(round(part, 4))} des charges, sous le minimum de "
            f"{_pct(PART_MINIMALE_VOIE_C)}, et pas de jeune entreprise universitaire.",
            ART_44_SEXIES_0_A,
        ),
        None,
    )


def eligibilite_jei(profil: ProfilEntreprise, jour: date) -> Eligibilite:
    fin = fin_exercice(profil.cloture_exercice, jour)
    p, _ = _parametres("JEI", fin)
    if profil.date_creation is None:
        age = Condition(
            f"Créée depuis moins de {p['age_maximum']:.0f} ans (2°)",
            "inconnu",
            "À renseigner : date de création.",
            ART_44_SEXIES_0_A,
        )
    else:
        annees = age_en_annees(profil.date_creation, fin)
        age = Condition(
            f"Créée depuis moins de {p['age_maximum']:.0f} ans (2°)",
            "oui" if annees < p["age_maximum"] else "non",
            f"Créée le {profil.date_creation:%d/%m/%Y} : {annees} ans révolus à la clôture du "
            f"{fin:%d/%m/%Y}.",
            ART_44_SEXIES_0_A,
        )
    recherche, voie = _recherche_jei(profil, p["part_depenses_recherche"])
    conditions = [
        _pme(profil, p, ART_44_SEXIES_0_A, "PME (1°)"),
        age,
        recherche,
        Condition(
            "Capital détenu à 50 % au moins par des personnes physiques ou assimilés (4°)",
            _oui_non(profil.capital_personnes_physiques),
            "Personnes physiques, autres JEI, fonds de capital-risque, fondations ou "
            "établissements de recherche.",
            ART_44_SEXIES_0_A,
        ),
        Condition(
            "Création nouvelle (5°)",
            _oui_non(profil.creation_nouvelle),
            "Pas créée dans le cadre d'une concentration, d'une restructuration, d'une "
            "extension d'activités préexistantes ou d'une reprise.",
            ART_44_SEXIES_0_A,
        ),
    ]
    return Eligibilite(
        "JEI",
        "Jeune entreprise innovante",
        _statut(conditions),
        conditions,
        a_confirmer=[
            "Les conditions s'apprécient à la clôture de chaque exercice : le statut se "
            "perd l'année où l'une d'elles n'est plus remplie.",
            "L'aide (exonérations de cotisations sociales patronales sur les salaires des "
            "chercheurs) dépend de la paie : elle n'est pas estimée ici.",
        ],
        voie=voie,
    )


def tester(profil: ProfilEntreprise, jour: date | None = None) -> list[Eligibilite]:
    """Éligibilité aux trois dispositifs suivis par le MVP, à la prochaine clôture."""
    jour = jour or date.today()
    return [
        eligibilite_cir(profil, jour),
        eligibilite_cii(profil, jour),
        eligibilite_jei(profil, jour),
    ]


def taille(profil: ProfilEntreprise) -> str | None:
    """Catégorie d'entreprise (décret n° 2008-1354) : TPE, PME, ETI ou GE."""
    if not _taille_connue(profil):
        return None
    effectif = profil.effectif or 0
    ca = profil.chiffre_affaires
    bilan = profil.total_bilan

    def sous(seuil_ca: int, seuil_bilan: int) -> bool:
        return (ca is not None and ca <= seuil_ca) or (bilan is not None and bilan <= seuil_bilan)

    if effectif < 10 and sous(2_000_000, 2_000_000):
        return "TPE"
    if effectif < 250 and sous(50_000_000, 43_000_000):
        return "PME"
    if effectif < 5000 and sous(1_500_000_000, 2_000_000_000):
        return "ETI"
    return "GE"
