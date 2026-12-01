"""Connecteur Sénat : amendements d'un texte (fichier CSV « jeu complet »).

Adresse : https://www.senat.fr/amendements/{session}/{texte}/jeu_complet_{session}_{texte}.csv

Particularités du fichier : encodage cp1252, séparateur tabulation, première ligne
``sep=``, noms de colonnes suivis d'espaces. Les numéros d'amendement d'une même partie
(« I-12 », « II-3 ») se suivent : un trou signale un amendement manquant.

Comme à l'Assemblée, le fichier est relu en entier à chaque passage, sans filtre de date :
seul ce qui a changé (texte ou sort) passe l'empreinte et part vers le lot 2.
"""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path

from leypilot.collecte.cibles import dans_perimetre
from leypilot.collecte.completude import Rapport, controler_numeros
from leypilot.collecte.sources.base import (
    Collecte,
    DocumentBrut,
    Source,
    TypeTexte,
    client_http,
    date_de_l_etape,
    etape_depuis_sort,
    numero_de_base,
    telecharger,
)
from leypilot.collecte.textes import normaliser, texte_brut

NUMERO = re.compile(r"^\s*(?:(?P<partie>[IVX]+)-)?(?P<n>\d+)")


def url_jeu_complet(session: str, texte: str | int, commission: bool = False) -> str:
    if commission:
        return (
            f"https://www.senat.fr/amendements/commissions/{session}/{texte}/"
            f"jeu_complet_commission_{session}_{texte}.csv"
        )
    return f"https://www.senat.fr/amendements/{session}/{texte}/jeu_complet_{session}_{texte}.csv"


def _date(valeur: str | None) -> date | None:
    valeur = (valeur or "").strip()
    for forme in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(valeur[:10], forme).date()
        except ValueError:
            continue
    return None


def lignes_csv(contenu: bytes) -> list[dict[str, str]]:
    brut = contenu.decode("cp1252")
    lignes = brut.splitlines()
    if lignes and lignes[0].lower().startswith("sep="):
        lignes = lignes[1:]
    lecteur = csv.DictReader(io.StringIO("\n".join(lignes)), delimiter="\t")
    if lecteur.fieldnames is None:
        return []
    lecteur.fieldnames = [c.strip().lstrip("﻿") for c in lecteur.fieldnames]
    return [{k: (v or "").strip() for k, v in ligne.items() if k} for ligne in lecteur]


def lire_fichier(chemin: Path, session: str, texte: str | int) -> Collecte:
    documents, numeros = [], defaultdict(list)
    lignes = lignes_csv(chemin.read_bytes())
    for ligne in lignes:
        numero = ligne.get("Numéro", "")
        base = numero_de_base(numero)
        if trouve := NUMERO.match(numero):
            numeros[trouve["partie"] or "-"].append(int(trouve["n"]))
        dispositif, objet = texte_brut(ligne.get("Dispositif")), texte_brut(ligne.get("Objet"))
        if not dans_perimetre(dispositif, objet):
            continue
        sort = ligne.get("Sort") or None
        etape = etape_depuis_sort(sort)
        depot = _date(ligne.get("Date de dépôt"))
        documents.append(
            DocumentBrut(
                source=Source.SENAT,
                identifiant=f"{session}/{texte}/{base}",
                nature="AMENDEMENT",
                type_texte=TypeTexte.AMENDEMENT,
                titre=f"Amendement n° {numero}",
                date_document=date_de_l_etape(
                    etape, depot, _date(ligne.get("Date de saisie du sort"))
                ),
                url_officielle=ligne.get("Url amendement") or url_jeu_complet(session, texte),
                texte=normaliser(f"{dispositif}\nObjet :\n{objet}" if objet else dispositif),
                etat={"sort": sort, "date_sort": ligne.get("Date de saisie du sort")},
                meta={
                    "session": session,
                    "texte": str(texte),
                    "article": ligne.get("Subdivision"),
                    "auteur": ligne.get("Auteur"),
                    "date_depot": depot,
                    "numero_complet": numero,
                },
                numero_amendement=base,
                etape=etape,
                chemin_brut=chemin.name,
            )
        )
    ecarts, attendus, recus, manquants = [], 0, 0, 0
    for partie, liste in sorted(numeros.items()):
        rapport = controler_numeros(liste, "amendement")
        attendus, recus = attendus + rapport.attendus, recus + rapport.recus
        manquants += rapport.manquants
        ecarts += [f"partie {partie} : {e}" for e in rapport.ecarts]
    return Collecte(
        source=Source.SENAT,
        fichier=chemin.name,
        documents=documents,
        controle=Rapport(attendus=attendus, recus=recus, ecarts=ecarts, manquants=manquants),
        nb_lus=len(lignes),
    )


class ConnecteurSenat:
    """Un connecteur par texte suivi (projet de loi de finances, en séance ou en commission)."""

    source = Source.SENAT

    def __init__(
        self, dossier_brut: Path, session: str, texte: str | int, commission: bool = False
    ) -> None:
        self.dossier = dossier_brut / "senat"
        self.session, self.texte, self.commission = session, texte, commission

    def recuperer(self, depuis: date) -> Iterator[Collecte]:
        """``depuis`` n'est pas utilisé : le fichier est relu en entier (voir plus haut)."""
        suffixe = "_commission" if self.commission else ""
        nom = f"jeu_complet_{self.session}_{self.texte}{suffixe}_{date.today():%Y%m%d}.csv"
        with client_http() as client:
            chemin = telecharger(
                client,
                url_jeu_complet(self.session, self.texte, self.commission),
                self.dossier / nom,
            )
        yield lire_fichier(chemin, self.session, self.texte)
