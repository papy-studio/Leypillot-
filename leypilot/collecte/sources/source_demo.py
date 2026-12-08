"""Connecteur de **source-demo**, le site de démonstration où l'équipe dépose ses textes.

Il se comporte comme une vraie source réglementaire : Leypilot lit le flux du site,
télécharge chaque document, le range dans la table ``document`` et en extrait les
changements, exactement comme pour l'Assemblée ou le Journal officiel. Rien n'est écrit
en base par le site lui-même.

Le site publie (voir ``source_demo/app.py``) :

- ``GET /flux.json`` : la liste des documents déposés, avec un en-tête ``ETag``. Leypilot
  la relit toutes les quelques secondes avec ``If-None-Match`` : tant que rien n'a été
  déposé, le site répond 304 sans corps, et rien d'autre ne se passe ;
- ``GET /documents/{id}/{nom}`` : le fichier tel qu'il a été déposé (.txt, .md, .pdf,
  .docx, .html).

Nature du document. Elle se lit dans un en-tête facultatif, en tête du fichier :

    Type : amendement            (amendement, projet de loi, texte adopté, loi, décret…)
    Numéro : I-1234
    Sort : adopté                (amendements : adopté, rejeté, retiré, tombé)
    Date : 07/12/2026
    Dossier : PLF 2027

Sans en-tête, elle est devinée dans les premières lignes (« Amendement n° … », « Texte
adopté », « LOI n° … »). Deux dépôts du même amendement (même numéro) sont deux versions
du même document : déposé, puis adopté.
"""

from __future__ import annotations

import html
import io
import logging
import re
import unicodedata
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import httpx

from leypilot.collecte.completude import Rapport
from leypilot.collecte.sources.base import (
    Collecte,
    DocumentBrut,
    Source,
    TypeTexte,
    client_http,
    etape_depuis_sort,
)
from leypilot.collecte.textes import normaliser

journal = logging.getLogger(__name__)

DOSSIER_PAR_DEFAUT = "DEMO"  # un seul dossier législatif : les dépôts d'une même mesure se suivent
FORMATS = (".txt", ".md", ".pdf", ".docx", ".html", ".htm")


class FormatNonLu(ValueError):
    """Le fichier n'est pas dans un format que Leypilot sait lire."""


# ---------------------------------------------------------------- texte du fichier


def texte_du_fichier(nom: str, contenu: bytes) -> str:
    """Texte brut d'un fichier déposé, selon son extension."""
    extension = Path(nom).suffix.lower()
    if extension in (".txt", ".md"):
        try:
            return contenu.decode("utf-8-sig")
        except UnicodeDecodeError:
            return contenu.decode("cp1252")
    if extension in (".html", ".htm"):
        brut = contenu.decode("utf-8", errors="replace")
        brut = re.sub(r"<\s*(?:br\s*/?|/p|/div|/li|/h\d)\s*>", "\n", brut, flags=re.IGNORECASE)
        return html.unescape(re.sub(r"<[^>]+>", "", brut))
    if extension == ".pdf":
        from pypdf import PdfReader

        lecteur = PdfReader(io.BytesIO(contenu))
        return "\n".join(page.extract_text() or "" for page in lecteur.pages)
    if extension == ".docx":
        with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
            xml = archive.read("word/document.xml").decode("utf-8")
        paragraphes = re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.DOTALL)
        return "\n".join(
            html.unescape("".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, flags=re.DOTALL)))
            for p in paragraphes
        )
    raise FormatNonLu(f"format « {extension or 'sans extension'} » non lu ({', '.join(FORMATS)})")


# ---------------------------------------------------------------- nature du document


def _sans_accents(texte: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn"
    ).lower()


_CLE = re.compile(r"^\s*([A-Za-zÀ-ÿ ]{3,20}?)\s*:\s*(.+?)\s*$")
CLES = {
    "type": "type",
    "nature": "type",
    "numero": "numero",
    "sort": "sort",
    "date": "date",
    "dossier": "dossier",
    "titre": "titre",
}
TYPES = {
    "amendement": TypeTexte.AMENDEMENT,
    "projet de loi": TypeTexte.PROJET_LOI,
    "proposition de loi": TypeTexte.PROPOSITION_LOI,
    "texte adopte": TypeTexte.TEXTE_ADOPTE,
    "loi": TypeTexte.LOI,
    "ordonnance": TypeTexte.ORDONNANCE,
    "decret": TypeTexte.DECRET,
    "arrete": TypeTexte.ARRETE,
    "doctrine": TypeTexte.DOCTRINE,
    "bofip": TypeTexte.DOCTRINE,
}
# Dans les premières lignes, quand l'en-tête ne dit rien : du plus précis au plus large.
_INDICES = (
    (re.compile(r"\bamendement\b"), TypeTexte.AMENDEMENT),
    (
        re.compile(
            r"\btexte adopte\b|\bpetite loi\b|\badopte par l'assemblee|\badopte par le senat"
        ),
        TypeTexte.TEXTE_ADOPTE,
    ),
    (re.compile(r"\bproposition de loi\b"), TypeTexte.PROPOSITION_LOI),
    (re.compile(r"\bprojet de loi\b"), TypeTexte.PROJET_LOI),
    (re.compile(r"^\s*loi n|\bjournal officiel\b"), TypeTexte.LOI),
    (re.compile(r"^\s*ordonnance n"), TypeTexte.ORDONNANCE),
    (re.compile(r"^\s*decret n"), TypeTexte.DECRET),
    (re.compile(r"^\s*arrete du"), TypeTexte.ARRETE),
    (re.compile(r"\bboi-"), TypeTexte.DOCTRINE),
)
_NUMERO_AMENDEMENT = re.compile(
    r"amendement\s+n\s*[°o]?\s*([A-Z]{0,4}-?\d+[A-Za-z0-9-]*)", re.IGNORECASE
)
_NUMERO_LOI = re.compile(
    r"(?:loi|ordonnance|decret|décret)\s+n\s*[°o]?\s*(\d{4}-\d+)", re.IGNORECASE
)
_DATE = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})|(\d{4})-(\d{2})-(\d{2})")


def lire_date(texte: str | None) -> date | None:
    trouve = _DATE.search(texte or "")
    if trouve is None:
        return None
    try:
        if trouve.group(1):
            return date(int(trouve.group(3)), int(trouve.group(2)), int(trouve.group(1)))
        return date(int(trouve.group(4)), int(trouve.group(5)), int(trouve.group(6)))
    except ValueError:
        return None


def separer_entete(texte: str) -> tuple[dict[str, str], str]:
    """En-tête « Clé : valeur » en tête du fichier (facultatif), puis le corps."""
    lignes = texte.splitlines()
    entete: dict[str, str] = {}
    debut = 0
    for i, ligne in enumerate(lignes):
        if not ligne.strip():
            if entete:  # ligne vide après l'en-tête : fin de l'en-tête
                debut = i + 1
                break
            continue
        trouve = _CLE.match(ligne)
        cle = CLES.get(_sans_accents(trouve.group(1)).strip()) if trouve else None
        if trouve is None or cle is None:
            debut = i if entete else 0
            break
        entete[cle] = trouve.group(2)
        debut = i + 1
    return entete, "\n".join(lignes[debut:])


def _slug(texte: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", _sans_accents(texte)).strip("-").upper()[:60] or "SANS-NOM"


@dataclass(frozen=True)
class EntreeFlux:
    """Une ligne du flux de source-demo."""

    id: str
    nom: str
    url: str
    publie_le: datetime
    empreinte: str  # SHA-256 du fichier : un nouveau dépôt a une nouvelle empreinte

    @classmethod
    def depuis(cls, ligne: dict[str, Any], base: str) -> EntreeFlux:
        return cls(
            id=str(ligne["id"]),
            nom=str(ligne["nom"]),
            url=httpx.URL(base).join(str(ligne["url"])).__str__(),
            publie_le=datetime.fromisoformat(str(ligne["publie_le"])),
            empreinte=str(ligne["empreinte"]),
        )


def document_demo(entree: EntreeFlux, texte_fichier: str, chemin_brut: str = "") -> DocumentBrut:
    """Le document tel que Leypilot le range, d'après son en-tête ou ses premières lignes."""
    entete, corps = separer_entete(texte_fichier)
    corps = normaliser(corps)
    debut = _sans_accents("\n".join(corps.splitlines()[:6]))

    type_texte = TYPES.get(_sans_accents(entete.get("type", "")).strip())
    if type_texte is None:
        type_texte = next(
            (
                t
                for motif, t in _INDICES
                if any(motif.search(ligne) for ligne in debut.splitlines())
            ),
            TypeTexte.PROJET_LOI,
        )

    numero = entete.get("numero")
    if numero is None and type_texte == TypeTexte.AMENDEMENT:
        trouve = _NUMERO_AMENDEMENT.search(corps[:500])
        numero = trouve.group(1) if trouve else None
    elif numero is None and type_texte in (TypeTexte.LOI, TypeTexte.ORDONNANCE, TypeTexte.DECRET):
        trouve = _NUMERO_LOI.search(corps[:500])
        numero = trouve.group(1) if trouve else None

    sort = entete.get("sort")
    if sort is None and type_texte == TypeTexte.AMENDEMENT:
        trouve = re.search(r"^\s*sort\s*:?\s*(.+)$", corps, flags=re.IGNORECASE | re.MULTILINE)
        sort = trouve.group(1).strip() if trouve else None
    etape = etape_depuis_sort(sort) if type_texte == TypeTexte.AMENDEMENT else None
    if type_texte == TypeTexte.TEXTE_ADOPTE:
        etape = "adoption"

    # Même amendement (même numéro) = même document : le dépôt puis l'adoption en sont
    # deux versions. Sans numéro, le nom du fichier sert d'identité.
    cle = numero or Path(entree.nom).stem
    identifiant = f"DEMO-{type_texte.value.upper()}-{_slug(cle)}"
    titre = entete.get("titre") or next(
        (ligne for ligne in corps.splitlines() if ligne.strip()), entree.nom
    )
    etat: dict[str, Any] = {"sort": sort} if type_texte == TypeTexte.AMENDEMENT else {}
    if type_texte == TypeTexte.TEXTE_ADOPTE:
        etat = {"etat": "adopté"}
    return DocumentBrut(
        source=Source.DEMO,
        identifiant=identifiant,
        nature=type_texte.value.upper(),
        type_texte=type_texte,
        titre=titre[:300],
        date_document=lire_date(entete.get("date")) or entree.publie_le.date(),
        url_officielle=entree.url,
        texte=corps,
        etat=etat,
        meta={"fichier": entree.nom, "depot": entree.id, "entete": entete, "fictif": True},
        dossier_legislatif=entete.get("dossier") or DOSSIER_PAR_DEFAUT,
        numero_amendement=numero if type_texte == TypeTexte.AMENDEMENT else None,
        etape=etape,
        chemin_brut=chemin_brut,
    )


# ---------------------------------------------------------------- connecteur


class ConnecteurSourceDemo:
    """Lit source-demo comme une source réglementaire (interface ``recuperer(depuis)``).

    ``verifier()`` fait la requête conditionnelle sur le flux ; ``recuperer()`` lit tous
    les documents du dernier flux reçu (le dépôt du lot 1 ignore ceux déjà enregistrés,
    à l'identique) ; ``valider()`` retient l'ETag une fois le flux enregistré en base, pour
    qu'un échec d'enregistrement soit retenté au passage suivant."""

    source = Source.DEMO

    def __init__(self, url: str, dossier_brut: Path, client: httpx.Client | None = None) -> None:
        self.url = url.rstrip("/") + "/"
        self.dossier = dossier_brut / "source_demo"
        # Relu toutes les quelques secondes : une connexion neuve à chaque lecture, sinon le
        # serveur (5 s d'inactivité chez uvicorn) ferme parfois celle qu'on réutilise.
        self.client = client or client_http(timeout=15, garder_connexion=False)
        self.etag: str | None = None
        self.flux: list[EntreeFlux] = []
        self._etag_recu: str | None = None
        self._textes: dict[str, str] = {}  # empreinte du fichier -> texte extrait

    def verifier(self) -> bool:
        """Vrai si le flux a changé depuis le dernier passage validé (ou au premier)."""
        entetes = {"If-None-Match": self.etag} if self.etag else {}
        reponse = self.client.get(self.url + "flux.json", headers=entetes)
        if reponse.status_code == 304:
            return False
        reponse.raise_for_status()
        self.flux = [EntreeFlux.depuis(ligne, self.url) for ligne in reponse.json()["documents"]]
        self._etag_recu = reponse.headers.get("etag")
        return True

    def valider(self) -> None:
        self.etag = self._etag_recu

    def recuperer(self, depuis: date) -> Iterator[Collecte]:
        if not self.flux and self._etag_recu is None:
            self.verifier()
        # Une source donne l'état actuel de chaque document : quand un même document a été
        # déposé deux fois (amendement déposé, puis adopté), seul le dernier dépôt compte.
        # Sinon l'ancien état reviendrait à chaque passage comme une nouvelle version.
        documents: dict[str, DocumentBrut] = {}
        ecarts: list[str] = []
        for entree in self.flux:
            try:
                texte = self._texte(entree)
            except (FormatNonLu, httpx.HTTPError, zipfile.BadZipFile, KeyError) as erreur:
                ecarts.append(f"{entree.nom} : {erreur}")
                continue
            except Exception as erreur:  # noqa: BLE001 : un fichier illisible n'arrête pas les autres
                ecarts.append(f"{entree.nom} : illisible ({type(erreur).__name__})")
                continue
            document = document_demo(entree, texte, f"{entree.id}_{entree.nom}")
            documents.pop(document.identifiant, None)  # garde l'ordre du dernier dépôt
            documents[document.identifiant] = document
        if self.flux:
            yield Collecte(
                Source.DEMO,
                "flux.json",
                list(documents.values()),
                Rapport(len(self.flux), len(self.flux) - len(ecarts), ecarts),
                nb_lus=len(self.flux),
            )

    def _texte(self, entree: EntreeFlux) -> str:
        if entree.empreinte not in self._textes:
            reponse = self.client.get(entree.url)
            reponse.raise_for_status()
            self.dossier.mkdir(parents=True, exist_ok=True)
            (self.dossier / f"{entree.id}_{Path(entree.nom).name}").write_bytes(reponse.content)
            self._textes[entree.empreinte] = texte_du_fichier(entree.nom, reponse.content)
        return self._textes[entree.empreinte]
