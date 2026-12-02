"""Point d'entrée de l'API FastAPI."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from leypilot.commun.config import reglages
from leypilot.commun.database import SessionLocal


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    scheduler = None
    try:
        if reglages.collecte_active:
            from leypilot.taches.collecte import (
                construire_connecteurs,
                creer_planificateur_collecte,
            )

            scheduler = creer_planificateur_collecte(
                SessionLocal,
                construire_connecteurs(reglages),
                fuseau_horaire=reglages.collecte_fuseau_horaire,
                budget_examen=reglages.collecte_budget_examen,
            )
            scheduler.start()
            application.state.collecte_scheduler = scheduler
        yield
    finally:
        if scheduler is not None and scheduler.running:
            scheduler.shutdown(wait=True)


app = FastAPI(title="Leypilot", version="0.1.0", lifespan=lifespan)


@app.get("/sante")
def sante() -> dict[str, str]:
    """Vérifie que l'API répond."""
    return {"statut": "ok"}
