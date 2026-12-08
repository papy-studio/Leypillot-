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
    routes_clients,
    routes_decisions,
    routes_mesures,
    routes_portefeuille,
    routes_push,
    routes_supervision,
)
from leypilot.commun.config import reglages
from leypilot.commun.database import SessionLocal


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    scheduler = None
    surveillance = None
    try:
        if reglages.source_demo_url:
            surveillance = _demarrer_source_demo()
            application.state.source_demo_scheduler = surveillance
        if reglages.collecte_active:
            from leypilot.taches.collecte import (
                construire_connecteurs,
                creer_planificateur_collecte,
            )

            # Chaîne de nuit, dans l'ordre de la cascade : P1 → P2 → P3 → P4.
            scheduler = creer_planificateur_collecte(
                SessionLocal,
                construire_connecteurs(reglages),
                fuseau_horaire=reglages.collecte_fuseau_horaire,
                budget_examen=reglages.collecte_budget_examen,
                ensuite=_chaine_apres_collecte(),
            )
            scheduler.start()
            application.state.collecte_scheduler = scheduler
        yield
    finally:
        for planificateur in (scheduler, surveillance):
            if planificateur is not None and planificateur.running:
                planificateur.shutdown(wait=True)


def _chaine_apres_collecte() -> tuple:
    """Chaîne de nuit, dans l'ordre de la cascade, après la collecte (lot 1) : P2 → P3 → P4."""
    from functools import partial

    from leypilot.taches.chiffrage import executer_chiffrage
    from leypilot.taches.generer_alertes import executer_alertes
    from leypilot.taches.suivi_mesures import executer_suivi_mesures

    fuseau = reglages.collecte_fuseau_horaire
    return (
        partial(executer_suivi_mesures, fuseau_horaire=fuseau, configuration=reglages),
        partial(executer_chiffrage, fuseau_horaire=fuseau),
        partial(executer_alertes, fuseau_horaire=fuseau),
    )


def _demarrer_source_demo():
    """Démonstration : Leypilot relit source-demo en continu (SOURCE_DEMO_URL)."""
    from leypilot.collecte.config import reglages_collecte
    from leypilot.collecte.sources.source_demo import ConnecteurSourceDemo
    from leypilot.taches.source_demo import creer_surveillance_source_demo

    surveillance = creer_surveillance_source_demo(
        SessionLocal,
        ConnecteurSourceDemo(reglages.source_demo_url, reglages_collecte().dossier_donnees_brutes),
        intervalle_secondes=reglages.source_demo_intervalle,
        fuseau_horaire=reglages.collecte_fuseau_horaire,
        ensuite=_chaine_apres_collecte(),
    )
    surveillance.start()
    return surveillance


app = FastAPI(title="Leypilot", version="0.1.0", lifespan=lifespan)

for module in (
    routes_auth,
    routes_mesures,
    routes_decisions,
    routes_push,
    routes_supervision,
    routes_portefeuille,
    routes_clients,
):
    app.include_router(module.routeur)
app.include_router(routes_alertes.router)  # lot 4


@app.get("/sante")
def sante() -> dict[str, str]:
    """Vérifie que l'API répond."""
    return {"statut": "ok"}


# Monté en dernier : les routes ci-dessus restent prioritaires.
if reglages.web_dist and (Path(reglages.web_dist) / "index.html").is_file():
    app.mount("/", StaticFiles(directory=reglages.web_dist, html=True), name="web")
