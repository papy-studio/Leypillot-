"""Point d'entrée de l'API FastAPI.

Toutes les routes métier sont sous ``/api`` et demandent un jeton de consultant, sauf
``/api/auth/connexion``, ``/api/push/cle-publique`` et ``/sante``. Quand l'interface React
est compilée (``web/dist``), l'API la sert aussi à la racine : un seul conteneur suffit.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from leypilot.api import (
    routes_alertes,
    routes_auth,
    routes_decisions,
    routes_mesures,
    routes_push,
    routes_supervision,
)
from leypilot.commun.config import reglages
from leypilot.commun.database import SessionLocal


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    scheduler = None
    try:
        if reglages.collecte_active:
            from functools import partial

            from leypilot.taches.collecte import (
                construire_connecteurs,
                creer_planificateur_collecte,
            )
            from leypilot.taches.suivi_mesures import executer_suivi_mesures

            scheduler = creer_planificateur_collecte(
                SessionLocal,
                construire_connecteurs(reglages),
                fuseau_horaire=reglages.collecte_fuseau_horaire,
                budget_examen=reglages.collecte_budget_examen,
                ensuite=(
                    partial(
                        executer_suivi_mesures,
                        fuseau_horaire=reglages.collecte_fuseau_horaire,
                        configuration=reglages,
                    ),
                ),
            )
            scheduler.start()
            application.state.collecte_scheduler = scheduler
        yield
    finally:
        if scheduler is not None and scheduler.running:
            scheduler.shutdown(wait=True)


app = FastAPI(title="Leypilot", version="0.1.0", lifespan=lifespan)

for module in (routes_auth, routes_mesures, routes_decisions, routes_push, routes_supervision):
    app.include_router(module.routeur)
app.include_router(routes_alertes.router)  # lot 4


@app.get("/sante")
def sante() -> dict[str, str]:
    """Vérifie que l'API répond."""
    return {"statut": "ok"}


# Monté en dernier : les routes ci-dessus restent prioritaires.
if reglages.web_dist and (Path(reglages.web_dist) / "index.html").is_file():
    app.mount("/", StaticFiles(directory=reglages.web_dist, html=True), name="web")
