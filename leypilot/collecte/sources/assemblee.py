"""Connecteur Assemblée nationale : amendements (open data, archive JSON zippée).

Adresse : https://data.assemblee-nationale.fr (législature 17, « amendements_div_legis »).
Un fichier JSON par amendement. Les six derniers chiffres de l'UID sont le numéro
d'ordre de dépôt : un trou dans ces numéros signale un amendement manquant.

L'archive est une photo complète : elle est relue en entier à chaque passage, sans filtre
de date. Un amendement déposé en octobre et adopté hier doit être revu, sinon le lot 2
n'apprend jamais l'adoption. Les amendements inchangés sont écartés plus loin par leur
empreinte (``depot.enregistrer_collecte``).
"""

from __future__ import annotations

import json
import zipfile
from collections import defaultdict
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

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

URL_AMENDEMENTS = (
    "https://data.assemblee-nationale.fr/static/openData/repository/17/loi/"
    "amendements_div_legis/Amendements.json.zip"
)
URL_AMENDEMENT = "https://www.assemblee-nationale.fr/dyn/opendata/{}.json"


def _valeur(valeur: Any) -> Any:
    """Les exports de l'AN écrivent une valeur absente ``{"@xsi:nil": "true"}`` et non
    ``null`` (vu le 6 décembre sur 8 728 des 20 000 premiers amendements, pour
    ``dateSort``) : on la ramène à ``None``."""
    if isinstance(valeur, dict) and valeur.get("@xsi:nil") == "true":
        return None
    return valeur


def _date(valeur: Any) -> date | None:
    valeur = _valeur(valeur)
    if not isinstance(valeur, str) or not valeur:
        return None
    try:
        return date.fromisoformat(valeur[:10])
    except ValueError:
        return None


def document_amendement(donnees: dict[str, Any]) -> DocumentBrut:
    """Un amendement au format de la source vers un ``DocumentBrut`` (sans filtre)."""
    amendement = donnees.get("amendement", donnees)  # l'enveloppe varie selon les exports
    ident = amendement.get("identification") or {}
    corps = (amendement.get("corps") or {}).get("contenuAuteur") or {}
    vie = amendement.get("cycleDeVie") or {}
    division = (amendement.get("pointeurFragmentTexte") or {}).get("division") or {}
    sort = _valeur(vie.get("sort"))
    if isinstance(sort, dict):  # certains exports donnent {"libelle": …}
        sort = sort.get("libelle") or sort.get("sortEnSeance")
    dispositif = texte_brut(_valeur(corps.get("dispositif")))
    expose = texte_brut(_valeur(corps.get("exposeSommaire")))
    uid = amendement.get("uid", "")
    etape = etape_depuis_sort(sort)
    depot = _date(vie.get("dateDepot"))
    numero = ident.get("numeroLong") or ident.get("numeroOrdreDepot")
    return DocumentBrut(
        source=Source.AN,
        identifiant=uid,
        nature="AMENDEMENT",
        type_texte=TypeTexte.AMENDEMENT,
        titre=f"Amendement n° {numero}" if numero else None,
        date_document=date_de_l_etape(etape, depot, _date(vie.get("dateSort"))),
        url_officielle=URL_AMENDEMENT.format(uid),
        texte=normaliser(f"{dispositif}\nExposé sommaire :\n{expose}" if expose else dispositif),
        etat={
            "sort": sort,
            "etat": _valeur(vie.get("etatDesTraitements")),
            "date_sort": _valeur(vie.get("dateSort")),
        },
        meta={
            "texte_legislatif": amendement.get("texteLegislatifRef"),
            "organe": ident.get("prefixeOrganeExamen"),
            "numero_ordre": ident.get("numeroOrdreDepot"),
            "article": division.get("articleDesignation"),
            "date_depot": depot,
        },
        numero_amendement=numero_de_base(str(numero)) if numero else None,
        etape=etape,
    )


def lire_archive(chemin: Path) -> Collecte:
    documents, numeros = [], defaultdict(list)
    lus = 0
    with zipfile.ZipFile(chemin) as archive:
        for nom in archive.namelist():
            if not nom.endswith(".json"):
                continue
            document = document_amendement(json.loads(archive.read(nom)))
            lus += 1
            ordre = str(document.meta.get("numero_ordre") or "")
            texte_ref = document.meta.get("texte_legislatif")
            if texte_ref and ordre.isdigit():
                numeros[(texte_ref, document.meta.get("organe"))].append(int(ordre))
            if dans_perimetre(document.texte):
                document.chemin_brut = f"{chemin.name}#{nom}"
                documents.append(document)

    # Contrôle limité aux textes qui portent au moins un amendement du périmètre.
    textes_suivis = {d.meta.get("texte_legislatif") for d in documents}
    ecarts, attendus, recus, manquants = [], 0, 0, 0
    for (texte_ref, organe), liste in sorted(numeros.items(), key=lambda x: str(x[0])):
        if texte_ref not in textes_suivis:
            continue
        rapport = controler_numeros(liste, "amendement")
        attendus, recus = attendus + rapport.attendus, recus + rapport.recus
        manquants += rapport.manquants
        ecarts += [f"{texte_ref} [{organe}] : {e}" for e in rapport.ecarts]
    return Collecte(
        source=Source.AN,
        fichier=chemin.name,
        documents=documents,
        controle=Rapport(attendus=attendus, recus=recus, ecarts=ecarts, manquants=manquants),
        nb_lus=lus,
    )


class ConnecteurAN:
    source = Source.AN

    def __init__(self, dossier_brut: Path, url: str = URL_AMENDEMENTS) -> None:
        self.dossier = dossier_brut / "an"
        self.url = url

    def recuperer(self, depuis: date) -> Iterator[Collecte]:
        """``depuis`` n'est pas utilisé : l'archive est relue en entier (voir plus haut)."""
        # Délai par lecture, pas pour tout le fichier : vu le 6 décembre, le serveur peut
        # se figer au milieu des 380 Mo ; au bout de 2 minutes, ``telecharger`` reprend.
        with client_http(timeout=120) as client:
            chemin = telecharger(
                client, self.url, self.dossier / f"Amendements_{date.today():%Y%m%d}.json.zip"
            )
        yield lire_archive(chemin)
