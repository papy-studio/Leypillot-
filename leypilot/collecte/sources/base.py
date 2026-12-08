"""Interface commune des connecteurs (S1) et format d'un document collecté."""

from __future__ import annotations

import re
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

import httpx

from leypilot.collecte.completude import Rapport
from leypilot.collecte.textes import empreinte_etat, empreinte_texte

# En-tête HTTP : ASCII seulement (httpx refuse les accents dans les en-têtes).
AGENT = "Leypilot/0.1 (projet etudiant, Ecole Centrale Casablanca)"


class Source(StrEnum):
    JORF = "JORF"  # Journal officiel (fichiers DILA)
    LEGI = "LEGI"  # codes consolidés (fichiers DILA ou API PISTE)
    AN = "AN"  # Assemblée nationale
    SENAT = "SENAT"
    BOFIP = "BOFIP"
    DEMO = "DEMO"  # source-demo : site de démonstration où l'équipe dépose ses textes


class TypeTexte(StrEnum):
    """Mêmes valeurs que ``leypilot.mesure.entree.TypeTexte`` (lot 2)."""

    PROJET_LOI = "projet_loi"
    PROPOSITION_LOI = "proposition_loi"
    AMENDEMENT = "amendement"
    TEXTE_ADOPTE = "texte_adopte"
    LOI = "loi"
    ORDONNANCE = "ordonnance"
    DECRET = "decret"
    ARRETE = "arrete"
    DOCTRINE = "doctrine"
    VERSION_CONSOLIDEE = "version_consolidee"  # LEGI : pas encore prévu par le lot 2


@dataclass
class DocumentBrut:
    """Un texte reçu d'une source, déjà normalisé, avant enregistrement en base."""

    source: Source
    identifiant: str  # JORFTEXT…, UID d'amendement, n° Sénat, identifiant BOFiP
    nature: str  # valeur brute de la source (LOI, DECRET, AMENDEMENT…)
    type_texte: TypeTexte
    titre: str | None
    date_document: date | None
    url_officielle: str
    texte: str  # normalisé (voir textes.normaliser)
    etat: dict[str, Any] = field(default_factory=dict)  # sort, état, dates : empreinte_etat
    meta: dict[str, Any] = field(default_factory=dict)
    nor: str | None = None
    eli: str | None = None
    dossier_legislatif: str | None = None
    numero_amendement: str | None = None
    etape: str | None = None  # étape explicite pour le lot 2 (adoption, rejet…), sinon déduite
    chemin_brut: str = ""

    @property
    def empreinte_texte(self) -> str:
        return empreinte_texte(self.texte)

    @property
    def empreinte_etat(self) -> str:
        return empreinte_etat(self.etat)


@dataclass
class Collecte:
    """Résultat d'un passage de connecteur : documents du périmètre et contrôle."""

    source: Source
    fichier: str | None
    documents: list[DocumentBrut]
    controle: Rapport
    nb_lus: int = 0  # documents lus avant le filtre de périmètre


class Connecteur(Protocol):
    """Interface imposée par la répartition : ``recuperer(depuis)``."""

    source: Source

    def recuperer(self, depuis: date) -> Iterator[Collecte]:
        """Une ``Collecte`` par fichier ou par lot publié depuis la date donnée."""
        ...


def client_http(timeout: float = 120, garder_connexion: bool = True) -> httpx.Client:
    """Client HTTP des sources. ``garder_connexion=False`` ouvre une connexion neuve à chaque
    requête : pour une source relue à intervalle court, une connexion gardée ouverte peut
    être fermée par le serveur au moment même où on la réutilise (« Connection reset »)."""
    limites = httpx.Limits() if garder_connexion else httpx.Limits(max_keepalive_connections=0)
    return httpx.Client(
        headers={"User-Agent": AGENT}, timeout=timeout, follow_redirects=True, limits=limites
    )


ESSAIS_TELECHARGEMENT = 5
PAUSE_ENTRE_ESSAIS = 2.0  # secondes, doublée à chaque essai


def telecharger(
    client: httpx.Client,
    url: str,
    destination: Path,
    essais: int = ESSAIS_TELECHARGEMENT,
    pause: float = PAUSE_ENTRE_ESSAIS,
) -> Path:
    """Télécharge en flux vers ``destination`` (fichier brut conservé tel quel).

    Vu le 6 décembre : le serveur de la DILA coupe parfois la connexion au milieu d'une
    archive (« Server disconnected »). On reprend alors là où on s'était arrêté (en-tête
    Range), au plus ``essais`` fois, au lieu de perdre toute la source pour la nuit.

    La reprise n'a lieu que si le fichier n'a pas changé sur le serveur entre-temps
    (en-tête If-Range) : vu le même jour, l'AN a republié son archive pendant un
    téléchargement, et coller la fin de la nouvelle au début de l'ancienne donnait un
    ZIP corrompu (« Bad CRC-32 »). La taille finale est contrôlée."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    partiel = destination.with_suffix(destination.suffix + ".partiel")
    partiel.unlink(missing_ok=True)
    validateur: str | None = None  # ETag fort ou Last-Modified de la première réponse
    for essai in range(1, essais + 1):
        deja = partiel.stat().st_size if partiel.exists() else 0
        entetes = {"Range": f"bytes={deja}-", "If-Range": validateur} if deja and validateur else {}
        try:
            with client.stream("GET", url, headers=entetes) as reponse:
                reponse.raise_for_status()
                # 206 : le serveur reprend ; 200 : il renvoie tout (fichier changé, ou
                # reprise impossible), on repart de zéro.
                reprise = bool(entetes) and reponse.status_code == 206
                if not reprise:
                    validateur = _validateur(reponse)
                attendu = _taille_totale(reponse)
                with partiel.open("ab" if reprise else "wb") as fichier:
                    for bloc in reponse.iter_bytes():  # écrit au fil de l'eau
                        fichier.write(bloc)
            recu = partiel.stat().st_size
            if attendu is not None and recu != attendu:
                raise httpx.ReadError(f"fichier incomplet : {recu} octets sur {attendu}")
            break
        except httpx.TransportError:
            if essai == essais:
                raise
            time.sleep(pause * 2 ** (essai - 1))
    partiel.replace(destination)
    return destination


def _validateur(reponse: httpx.Response) -> str | None:
    etag = reponse.headers.get("etag")
    if etag and not etag.startswith("W/"):  # If-Range n'accepte pas un ETag faible
        return etag
    return reponse.headers.get("last-modified")


def _taille_totale(reponse: httpx.Response) -> int | None:
    """Taille du fichier entier annoncée par le serveur (None si inconnue ou compressée)."""
    if "content-encoding" in reponse.headers:
        return None
    plage = reponse.headers.get("content-range", "")
    if reponse.status_code == 206 and "/" in plage and not plage.endswith("/*"):
        return int(plage.rsplit("/", 1)[1])
    longueur = reponse.headers.get("content-length")
    return int(longueur) if reponse.status_code == 200 and longueur else None


# Sort d'un amendement (AN et Sénat) -> étape transmise au lot 2. Tout amendement qui ne
# sera pas dans le texte (rejeté, tombé, retiré, non soutenu, irrecevable) devient « rejet » :
# la mesure qu'il portait est abandonnée. Le sort brut reste dans ``etat`` et ``meta``.
# Proposition à valider avec la personne 2.
_SORTS_ADOPTION = ("adopt",)
_SORTS_REJET = ("rejet", "tomb", "retir", "non soutenu", "irrecevable", "non retenu")


_RECTIFICATION = re.compile(r"\s*(?:\(\s*rect[^)]*\)|rect\..*)$", re.IGNORECASE)


def numero_de_base(numero: str) -> str:
    """« I-74 rect. sexies » → « I-74 » : un amendement rectifié garde son identité, il
    devient une nouvelle version du même document (vu dans le vrai fichier du Sénat)."""
    return _RECTIFICATION.sub("", numero).strip()


def date_de_l_etape(etape: str | None, depot: date | None, sort: date | None) -> date | None:
    """Date que porte le document pour le lot 2 : celle du sort quand l'amendement a été
    adopté ou rejeté (la transition « votée » est datée du vote), sinon celle du dépôt."""
    if etape and sort:
        return sort
    return depot


def etape_depuis_sort(sort: str | None) -> str | None:
    if not sort:
        return None
    sort = sort.strip().lower()
    if sort.startswith(_SORTS_ADOPTION):
        return "adoption"
    if any(mot in sort for mot in _SORTS_REJET):
        return "rejet"
    return None
