"""Routes FastAPI du lot 4 — à inclure par P5 dans l'application :

    from leypilot.api.routes_alertes import router as router_alertes, get_conn_consultant
    app.include_router(router_alertes)
    app.dependency_overrides[get_conn_consultant] = <dépendance P5>

La dépendance ``get_conn_consultant`` appartient à P5 (JWT + connexion
``leypilot_app``). Elle doit fournir un tuple ``(conn, consultant_id)`` avec la
transaction ouverte et ``depot.ouvrir_contexte_consultant(conn, consultant_id)``
déjà appelé, pour que la RLS s'applique.

Rôle autorisé : consultant pour toutes les routes ci-dessous.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from leypilot.alertes import depot
from leypilot.alertes.modeles import AvisAlerte, ParametresConsultant, ParametresConsultantMaj

router = APIRouter(prefix="/alertes", tags=["alertes (lot 4)"])


def get_conn_consultant():  # pragma: no cover - remplacée par P5
    raise NotImplementedError("dépendance fournie par P5 via app.dependency_overrides")


# ----------------------------------------------------------------- paramètres / seuils
@router.get("/parametres", response_model=ParametresConsultant)
def lire_mes_parametres(ctx=Depends(get_conn_consultant)):
    conn, cid = ctx
    return depot.lire_parametres_consultant(conn, cid)


@router.patch("/parametres", response_model=ParametresConsultant)
def modifier_mes_parametres(maj: ParametresConsultantMaj, ctx=Depends(get_conn_consultant)):
    """Le consultant règle son seuil de score, son seuil d'urgence, le plafond
    d'alertes par jour, les dispositifs suivis, la relance."""
    conn, cid = ctx
    return depot.maj_parametres_consultant(conn, cid, maj)


# ----------------------------------------------------------------- centre de notifications
@router.get("")
def lister_mes_alertes(
    non_lues: bool = Query(False, description="seulement les alertes dont la version courante n'est pas lue"),
    limite: int = Query(50, ge=1, le=200),
    ctx=Depends(get_conn_consultant),
):
    conn, cid = ctx
    return depot.lister_alertes(conn, cid, non_lues_seulement=non_lues, limite=limite)


@router.get("/indicateurs")
def mes_indicateurs(ctx=Depends(get_conn_consultant)):
    conn, cid = ctx
    return {"part_alertes_utiles": depot.part_utiles_consultant(conn, cid)}


@router.get("/{alerte_id}")
def detail(alerte_id: int, ctx=Depends(get_conn_consultant)):
    conn, cid = ctx
    a = depot.detail_alerte(conn, alerte_id)   # RLS : None si l'alerte n'est pas à lui
    if a is None or a["consultant_id"] != cid:
        raise HTTPException(404, "alerte introuvable")
    return a


@router.post("/{alerte_id}/lue", status_code=204)
def marquer_lue(alerte_id: int, ctx=Depends(get_conn_consultant)):
    conn, cid = ctx
    if not depot.marquer_lue(conn, alerte_id, cid):
        raise HTTPException(404, "alerte introuvable")


@router.post("/{alerte_id}/avis", status_code=204)
def donner_avis(alerte_id: int, avis: AvisAlerte, ctx=Depends(get_conn_consultant)):
    conn, cid = ctx
    if depot.detail_alerte(conn, alerte_id) is None:
        raise HTTPException(404, "alerte introuvable")
    depot.donner_avis(conn, alerte_id, cid, avis)
