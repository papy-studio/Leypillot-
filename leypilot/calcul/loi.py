"""Paramètres lus dans le texte de loi collecté (lot 3, avec le fonds LEGI du lot 1).

Les fichiers YAML du moteur (``openfisca_leypilot/parametres``) doivent dire ce que dit
la loi. Ce module relit les valeurs dans la version consolidée des articles du CGI que
la collecte récupère chaque nuit (fonds LEGI de la DILA), et signale tout désaccord
avec le YAML. Le moteur ne lit jamais la loi directement : un écart est montré à un
humain, qui corrige le YAML (règle « une valeur, une source, une date »).

Chaque paramètre est retrouvé par une phrase type de l'article, recopiée de la version
en vigueur au 1er janvier 2026 (LEGIARTI000053544409 pour le 244 quater B). Si une
réécriture de l'article change la phrase, le paramètre est déclaré « introuvable » :
on le voit, au lieu de lire une mauvaise valeur.

    python -m leypilot.calcul.loi                        (articles en base, table document)
    python -m leypilot.calcul.loi --archive LEGI_….tar.gz
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from leypilot.calcul.parametres import charger, valeur_a_date

CGI = "code général des impôts"
ESPACES = "[   ]"


def pourcentage(texte: str) -> Decimal:
    """« 30 » (de « 30 % ») → 0.30."""
    return Decimal(texte.replace(",", ".")) / 100


def euros(texte: str) -> Decimal:
    """« 400 000 » → 400000."""
    return Decimal(re.sub(ESPACES, "", texte))


def millions(texte: str) -> Decimal:
    """« 100 » (de « 100 millions d'euros ») → 100000000."""
    return Decimal(texte.replace(",", ".")) * 1_000_000


def annees(texte: str) -> Decimal:
    """« huit » ou « 8 » (de « huit ans ») → 8."""
    nombres = {
        "cinq": 5,
        "six": 6,
        "sept": 7,
        "huit": 8,
        "neuf": 9,
        "dix": 10,
        "onze": 11,
        "douze": 12,
    }
    return Decimal(nombres.get(texte.lower(), texte))


@dataclass(frozen=True)
class Passage:
    """Où lire un paramètre : l'article, la phrase type (un groupe capturé), la conversion."""

    article: str
    motif: str
    conversion: Callable[[str], Decimal]


NOMBRE = r"(\d+(?:,\d+)?)"
MONTANT = rf"(\d{{1,3}}(?:{ESPACES}\d{{3}})*)"

# dispositif -> paramètre du YAML -> passage de la loi.
PASSAGES: dict[str, dict[str, Passage]] = {
    "CIR": {
        "taux": Passage(
            "244 quater B",
            rf"Le taux du crédit d'impôt est de {NOMBRE} % pour la fraction des dépenses de "
            r"recherche inférieure ou égale à",
            pourcentage,
        ),
        "seuil_depenses": Passage(
            "244 quater B",
            rf"fraction des dépenses de recherche inférieure ou égale à {NOMBRE} millions d'euros",
            millions,
        ),
        "taux_au_dela_seuil": Passage(
            "244 quater B",
            rf"et de {NOMBRE} % pour la fraction des dépenses de recherche supérieure à ce montant",
            pourcentage,
        ),
    },
    "CII": {
        "taux": Passage(
            "244 quater B",
            r"Pour les dépenses mentionnées au k du II, le taux du crédit d'impôt "
            rf"est de {NOMBRE} %",
            pourcentage,
        ),
        "plafond_depenses": Passage(
            "244 quater B",
            rf"Les dépenses mentionnées aux 1° à 6° entrent dans la base de calcul du crédit "
            rf"d'impôt recherche dans la limite globale de {MONTANT} € par an",
            euros,
        ),
    },
    "JEI": {
        "age_maximum": Passage(
            "44 sexies-0 A",
            r"est créée depuis moins de (\w+) ans",
            annees,
        ),
        "part_depenses_recherche": Passage(
            "44 sexies-0 A",
            rf"représentant au moins {NOMBRE} % des charges",
            pourcentage,
        ),
        "seuil_effectif_pme": Passage(
            "44 sexies-0 A", r"employant moins de (\d+) personnes", lambda t: Decimal(t)
        ),
        "seuil_ca_pme": Passage(
            "44 sexies-0 A", rf"chiffre d'affaires inférieur à {NOMBRE} millions d'euros", millions
        ),
        "seuil_bilan_pme": Passage(
            "44 sexies-0 A", rf"total du bilan inférieur à {NOMBRE} millions d'euros", millions
        ),
    },
}


@dataclass(frozen=True)
class ValeurLue:
    dispositif: str
    parametre: str
    valeur: Decimal | None  # None : phrase type introuvable dans cette version
    citation: str


def lire(article: str, texte: str) -> list[ValeurLue]:
    """Toutes les valeurs qu'on sait lire dans un article (numéro « 244 quater B »)."""
    texte = re.sub(r"\s+", " ", texte)
    lues = []
    for dispositif, passages in PASSAGES.items():
        for nom, passage in passages.items():
            if passage.article != article:
                continue
            trouve = re.search(passage.motif, texte)
            lues.append(
                ValeurLue(
                    dispositif,
                    nom,
                    passage.conversion(trouve.group(1)) if trouve else None,
                    trouve.group(0) if trouve else "",
                )
            )
    return lues


@dataclass(frozen=True)
class Controle:
    dispositif: str
    parametre: str
    yaml: Decimal | None
    loi: Decimal | None
    citation: str

    @property
    def etat(self) -> str:
        if self.loi is None:
            return "introuvable"
        if self.yaml is None:
            return "absent du YAML"
        return "ok" if self.yaml == self.loi else "écart"


def controler(article: str, texte: str, jour: date) -> list[Controle]:
    """Compare le YAML (valeur en vigueur au ``jour``) à la loi (version de ce jour)."""
    fichiers: dict[str, dict] = {}
    controles = []
    for lue in lire(article, texte):
        if lue.dispositif not in fichiers:
            try:
                fichiers[lue.dispositif] = charger(lue.dispositif)
            except FileNotFoundError:
                fichiers[lue.dispositif] = {}
        parametre = fichiers[lue.dispositif].get(lue.parametre)
        try:
            yaml = valeur_a_date(parametre["valeurs"], jour) if parametre else None
        except ValueError:  # aucune valeur à cette date
            yaml = None
        controles.append(Controle(lue.dispositif, lue.parametre, yaml, lue.valeur, lue.citation))
    return controles


@dataclass(frozen=True)
class VersionArticle:
    article: str
    date_debut: date
    texte: str
    url: str


def versions_en_base(session) -> list[VersionArticle]:
    """Dernière version de chaque article suivi, telle que la collecte l'a rangée."""
    from sqlalchemy import select

    from leypilot.collecte.sources.base import Source
    from leypilot.commun.modeles.collecte import Document

    articles = {p.article for passages in PASSAGES.values() for p in passages.values()}
    versions = []
    for article in sorted(articles):
        document = session.scalar(
            select(Document)
            .where(Document.source == Source.LEGI, Document.identifiant == f"{CGI}/{article}")
            .order_by(Document.version.desc())
        )
        if document is not None and document.date_document is not None:
            versions.append(
                VersionArticle(
                    article, document.date_document, document.texte, document.url_officielle or ""
                )
            )
    return versions


def versions_archive(chemin: Path) -> list[VersionArticle]:
    from leypilot.collecte.sources.legi import lire_archive

    return [
        VersionArticle(d.meta["num"], d.date_document, d.texte, d.url_officielle or "")
        for d in lire_archive(chemin).documents
        if d.date_document is not None
    ]


def rapport(versions: Iterable[VersionArticle]) -> tuple[list[str], int]:
    lignes, ecarts = [], 0
    for version in versions:
        lignes.append(
            f"Article {version.article} du CGI, version du {version.date_debut} : {version.url}"
        )
        for c in controler(version.article, version.texte, version.date_debut):
            ecarts += c.etat != "ok"
            lignes.append(
                f"  {c.etat.upper():<15} {c.dispositif} {c.parametre} : YAML {c.yaml}, loi {c.loi}"
                + (f"  « {c.citation} »" if c.citation else "")
            )
    return lignes, ecarts


def main(arguments: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(prog="python -m leypilot.calcul.loi")
    parseur.add_argument("--archive", type=Path, help="archive LEGI (sinon : la base)")
    args = parseur.parse_args(arguments)
    if args.archive:
        versions = versions_archive(args.archive)
    else:
        from leypilot.commun.database import SessionLocal

        with SessionLocal() as session:
            versions = versions_en_base(session)
    if not versions:
        print("Aucune version des articles suivis : lancer d'abord la collecte LEGI.")
        return 1
    lignes, ecarts = rapport(versions)
    print("\n".join(lignes))
    print(f"{ecarts} paramètre(s) à revoir." if ecarts else "Le YAML dit ce que dit la loi.")
    return 2 if ecarts else 0


if __name__ == "__main__":
    sys.exit(main())
