"""Périmètre de la veille : filtre large des documents et table cible des articles.

Deux niveaux de filtre :

1. ``dans_perimetre`` (niveau document) : volontairement large. Un doute fait entrer
   le texte, parce qu'un texte manqué ne se rattrape plus ensuite.
2. ``rattacher`` (niveau changement) : précis. Un changement n'est rattaché à un
   dispositif que s'il touche un article (ou une subdivision) de la table cible.

D'où vient la table : la table ``cible`` en base fait foi. ``depot.lire_table_cible``
la lit, puis ``utiliser_table`` la rend active pendant une collecte : tous les filtres
ci-dessous lisent la table active. Les valeurs écrites dans ce fichier ne servent qu'à
remplir la table au premier démarrage (``depot.charger_cibles``) et aux tests.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

CGI = "code général des impôts"
LPF = "livre des procédures fiscales"
LOI_JEI = "loi n° 2003-1311"


@dataclass(frozen=True)
class CibleArticle:
    dispositifs: tuple[str, ...]
    niveau: str  # « coeur » : porte le dispositif ; « connexe » : le modifie de l'extérieur


@dataclass(frozen=True)
class TableCible:
    """Ce que le filtre surveille : articles, subdivisions et mots-clés."""

    articles: dict[tuple[str, str], CibleArticle] = field(default_factory=dict)
    # (article, motif de la subdivision, dispositif) : une subdivision qui porte un autre
    # dispositif que l'article entier.
    subdivisions: tuple[tuple[str, re.Pattern[str], str], ...] = ()
    # (dispositif, motif) : mots-clés du filtre large.
    mots_cles: tuple[tuple[str, re.Pattern[str]], ...] = ()


def _motif(texte: str) -> re.Pattern[str]:
    return re.compile(texte, re.IGNORECASE)


# ------------------------------------------------------------------ valeurs initiales

ARTICLES_INITIAUX: dict[tuple[str, str], CibleArticle] = {
    (CGI, "244 quater B"): CibleArticle(("CIR",), "coeur"),
    (CGI, "44 sexies-0 A"): CibleArticle(("JEI",), "coeur"),
    (CGI, "44 sexies A"): CibleArticle(("JEI",), "coeur"),
    (CGI, "1383 D"): CibleArticle(("JEI",), "connexe"),
    (CGI, "1466 D"): CibleArticle(("JEI",), "connexe"),
    (LPF, "L. 80 B"): CibleArticle(("CIR", "JEI"), "connexe"),
    (LOI_JEI, "13"): CibleArticle(("JEI",), "connexe"),
    (LOI_JEI, "131"): CibleArticle(("JEI",), "connexe"),
}

# Le CII vit dans l'article du CIR : son taux est dans la quatrième phrase du premier
# alinéa du I, ses dépenses au k du II. Ces motifs sont sensibles à la casse.
SUBDIVISIONS_INITIALES: tuple[tuple[str, str, str], ...] = (
    ("244 quater B", r"\bk du II\b", "CII"),
    ("244 quater B", r"quatrième phrase (?:du premier alinéa )?du I\b", "CII"),
)

# Un sigle seul ne suffit pas toujours (dans la loi de finances pour 2025, « CIR »
# désigne aussi le contrat d'intégration républicaine), mais au niveau document on
# préfère un faux positif à un texte manqué.
MOTS_CLES_INITIAUX: tuple[tuple[str, str], ...] = (
    ("CIR", r"244\s*quater\s*b"),
    ("CIR", r"cr[ée]dit d'imp[ôo]t (?:en faveur de la )?recherche"),
    ("CIR", r"\bcir\b"),
    ("CII", r"cr[ée]dit d'imp[ôo]t innovation"),
    ("CII", r"\bcii\b"),
    ("JEI", r"44\s*sexies(?:-0)?\s*a"),
    ("JEI", r"1383\s*d|1466\s*d"),
    ("JEI", r"jeunes? entreprises? (?:universitaires?|innovantes?|d'innovation|de croissance)"),
    ("JEI", r"\b(?:jei|jeu)\b"),
)

TABLE_INITIALE = TableCible(
    articles=dict(ARTICLES_INITIAUX),
    subdivisions=tuple((a, re.compile(m), d) for a, m, d in SUBDIVISIONS_INITIALES),
    mots_cles=tuple((d, _motif(m)) for d, m in MOTS_CLES_INITIAUX),
)

# ------------------------------------------------------------------ table active

_TABLE_ACTIVE: ContextVar[TableCible] = ContextVar("table_cible", default=TABLE_INITIALE)


def table_active() -> TableCible:
    return _TABLE_ACTIVE.get()


@contextmanager
def utiliser_table(table: TableCible | None) -> Iterator[TableCible]:
    """Rend ``table`` active le temps du bloc (``None`` : garde la table active)."""
    if table is None:
        yield table_active()
        return
    jeton = _TABLE_ACTIVE.set(table)
    try:
        yield table
    finally:
        _TABLE_ACTIVE.reset(jeton)


# ------------------------------------------------------------------ filtres


def dans_perimetre(*champs: str | None) -> bool:
    """Vrai si l'un des champs (titre, dispositif, exposé, texte) évoque le périmètre."""
    texte = " ".join(c for c in champs if c).replace("’", "'")
    return any(motif.search(texte) for _, motif in table_active().mots_cles)


def est_cible(code: str | None, article: str | None) -> bool:
    return code is not None and article is not None and (code, article) in table_active().articles


def rattacher(articles: list[tuple[str | None, str]], localisation: str, passage: str) -> list[str]:
    """Dispositifs touchés par une opération, dans l'ordre, sans doublon."""
    table = table_active()
    resultat: list[str] = []
    zone = f"{localisation} {passage}"
    for code, article in articles:
        if code is None or (cible := table.articles.get((code, article))) is None:
            continue
        regle = [d for art, motif, d in table.subdivisions if art == article and motif.search(zone)]
        for dispositif in regle[:1] or cible.dispositifs:
            if dispositif not in resultat:
                resultat.append(dispositif)
    return resultat
