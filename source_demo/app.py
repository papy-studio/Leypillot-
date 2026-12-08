"""source-demo : le site de démonstration où l'équipe dépose des textes de loi fictifs.

Une page, une case de dépôt. Chaque fichier déposé est publié dans le flux que Leypilot
surveille en continu, comme une source réglementaire (connecteur
``leypilot/collecte/sources/source_demo.py``). Le site ne connaît pas Leypilot et
n'écrit rien dans sa base : c'est Leypilot qui vient lire.

    uvicorn source_demo.app:app --port 8100
    puis, dans le .env de Leypilot : SOURCE_DEMO_URL=http://localhost:8100

Routes :
- ``GET /`` : la page de dépôt ;
- ``PUT /depot/{nom}`` : dépôt d'un fichier (corps brut de la requête) ;
- ``GET /flux.json`` : la liste des documents, avec ETag (304 si rien n'a changé) ;
- ``GET /documents/{id}/{nom}`` : un fichier tel qu'il a été déposé ;
- ``GET /exemples/{nom}`` : les textes d'exemple du dossier ``source_demo/exemples``.

Les fichiers sont gardés dans ``source_demo/depot`` (ignoré par Git), ou dans le dossier
donné par ``SOURCE_DEMO_DOSSIER``. Pour repartir de zéro : arrêter le site et vider ce
dossier.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse

ICI = Path(__file__).parent
DOSSIER = Path(os.environ.get("SOURCE_DEMO_DOSSIER", ICI / "depot"))
EXEMPLES = ICI / "exemples"
INDEX = DOSSIER / "index.json"
FORMATS = (".txt", ".md", ".pdf", ".docx", ".html", ".htm")
TAILLE_MAX = 10 * 1024 * 1024  # 10 Mo
_verrou = threading.Lock()

app = FastAPI(title="source-demo", docs_url=None, redoc_url=None)


def _lire_index() -> list[dict]:
    if not INDEX.exists():
        return []
    return json.loads(INDEX.read_text(encoding="utf-8"))


def _nom_sur(nom: str) -> str:
    """Nom de fichier sans chemin ni caractère spécial (accents gardés)."""
    nom = Path(nom).name.strip()
    nom = re.sub(r"[^\w.\- ]", "_", nom, flags=re.UNICODE).strip(". ")
    return nom[:120] or "document.txt"


def _etag(documents: list[dict]) -> str:
    return (
        '"' + hashlib.sha256(json.dumps(documents, sort_keys=True).encode()).hexdigest()[:32] + '"'
    )


@app.put("/depot/{nom}", status_code=201)
async def deposer(nom: str, request: Request) -> dict:
    """Publie un fichier : il apparaît dans le flux dès la fin du dépôt."""
    nom = _nom_sur(nom)
    if Path(nom).suffix.lower() not in FORMATS:
        raise HTTPException(
            415, f"Format non lu par Leypilot. Formats acceptés : {', '.join(FORMATS)}."
        )
    contenu = await request.body()
    if not contenu:
        raise HTTPException(400, "Fichier vide.")
    if len(contenu) > TAILLE_MAX:
        raise HTTPException(413, "Fichier trop lourd (10 Mo au plus).")
    with _verrou:
        documents = _lire_index()
        numero = f"{len(documents) + 1:04d}"
        (DOSSIER / numero).mkdir(parents=True, exist_ok=True)
        (DOSSIER / numero / nom).write_bytes(contenu)
        entree = {
            "id": numero,
            "nom": nom,
            "url": f"documents/{numero}/{nom}",
            "publie_le": datetime.now(UTC).isoformat(timespec="seconds"),
            "empreinte": hashlib.sha256(contenu).hexdigest(),
            "taille": len(contenu),
        }
        documents.append(entree)
        INDEX.write_text(json.dumps(documents, ensure_ascii=False, indent=1), encoding="utf-8")
    return entree


@app.get("/flux.json")
def flux(request: Request) -> Response:
    """Ce que Leypilot lit. ETag : un 304 tant que rien n'a été déposé."""
    documents = _lire_index()
    etag = _etag(documents)
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers={"ETag": etag})
    corps = json.dumps(
        {"source": "source-demo", "fictif": True, "documents": documents}, ensure_ascii=False
    )
    return Response(
        corps, media_type="application/json", headers={"ETag": etag, "Cache-Control": "no-cache"}
    )


@app.get("/documents/{numero}/{nom}")
def document(numero: str, nom: str) -> FileResponse:
    chemin = DOSSIER / _nom_sur(numero) / _nom_sur(nom)
    if not re.fullmatch(r"\d{4}", numero) or not chemin.is_file():
        raise HTTPException(404, "Document introuvable.")
    return FileResponse(chemin, filename=chemin.name)


@app.get("/exemples/{nom}")
def exemple(nom: str) -> FileResponse:
    chemin = EXEMPLES / _nom_sur(nom)
    if not chemin.is_file():
        raise HTTPException(404, "Exemple introuvable.")
    return FileResponse(chemin, filename=chemin.name)


@app.get("/", response_class=HTMLResponse)
def page() -> str:
    exemples = sorted(p.name for p in EXEMPLES.glob("*.txt")) if EXEMPLES.is_dir() else []
    liens = "".join(f'<li><a href="exemples/{n}" download>{n}</a></li>' for n in exemples)
    page = (ICI / "page.html").read_text(encoding="utf-8")
    return page.replace("{{EXEMPLES}}", liens or "<li>Aucun exemple.</li>")
