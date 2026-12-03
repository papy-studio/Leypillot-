"""Routes FastAPI du lot 4, sous ``/api/alertes``.

Branchement dans ``leypilot/api/main.py`` (à ajouter par P5 ou par moi) :

    from leypilot.api.routes_alertes import router as router_alertes
    app.include_router(router_alertes)          # le préfixe /api/alertes est déjà dans le routeur

Dépendances de la plateforme (``leypilot/api/securite.py``, PR #8) :
    SessionDep   : session SQLAlchemy de la requête (rôle ``leypilot_app``, soumis à la RLS)
    ConsultantDep: consultant authentifié par le JWT (objet avec ``.id``, ou l'id lui-même)

Chaque requête ouvre le contexte RLS (``app.consultant_id``) avant toute lecture, donc un
consultant ne voit que son portefeuille, même si une requête SQL oubliait un filtre.
Un seul rôle : le consultant.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from leypilot.alertes import depot
from leypilot.alertes.modeles import AvisAlerte, ParametresConsultant, ParametresConsultantMaj
from leypilot.api.securite import ConsultantDep, SessionDep

router = APIRouter(prefix="/api/alertes", tags=["alertes (lot 4)"])


def _contexte(session: SessionDep, consultant: ConsultantDep):
    cid = int(getattr(consultant, "id", consultant))
    depot.ouvrir_contexte_consultant(session, cid)
    return session, cid


Ctx = Annotated[tuple, Depends(_contexte)]


# Les routes fixes viennent AVANT /{alerte_id}, sinon « parametres » serait lu comme un id.
@router.get("/parametres", response_model=ParametresConsultant)
def lire_mes_parametres(ctx: Ctx):
    session, cid = ctx
    return depot.lire_parametres_consultant(session, cid)


@router.patch("/parametres", response_model=ParametresConsultant)
def modifier_mes_parametres(maj: ParametresConsultantMaj, ctx: Ctx):
    """Le consultant règle son seuil de score, son seuil d'urgence, le plafond d'alertes par
    jour, les dispositifs suivis, la relance. Seuls les champs envoyés sont modifiés."""
    session, cid = ctx
    p = depot.maj_parametres_consultant(session, cid, maj)
    session.commit()
    return p


@router.get("/indicateurs")
def mes_indicateurs(ctx: Ctx):
    session, cid = ctx
    return {"part_alertes_utiles": depot.part_utiles_consultant(session, cid)}


@router.get("/actions")
def mes_actions(ctx: Ctx):
    """Actions à traiter : jamais décidées, ou reportées dont la date de report est échue
    (dernière décision du ``journal_decision``)."""
    session, cid = ctx
    return depot.lister_actions(session, cid, date.today())


@router.get("")
def lister_mes_alertes(
    ctx: Ctx,
    non_lues: bool = Query(False, description="seulement les alertes dont la version courante n'est pas lue"),
    limite: int = Query(50, ge=1, le=200),
):
    session, cid = ctx
    return depot.lister_alertes(session, cid, non_lues_seulement=non_lues, limite=limite)


@router.get("/{alerte_id}")
def detail(alerte_id: int, ctx: Ctx):
    session, cid = ctx
    a = depot.detail_alerte(session, alerte_id)   # la RLS renvoie None si l'alerte n'est pas à lui
    if a is None or a["consultant_id"] != cid:
        raise HTTPException(404, "alerte introuvable")
    return a


@router.post("/{alerte_id}/lue", status_code=204)
def marquer_lue(alerte_id: int, ctx: Ctx):
    session, cid = ctx
    if not depot.marquer_lue(session, alerte_id, cid):
        raise HTTPException(404, "alerte introuvable")
    session.commit()


@router.post("/{alerte_id}/avis", status_code=204)
def donner_avis(alerte_id: int, avis: AvisAlerte, ctx: Ctx):
    session, cid = ctx
    if depot.detail_alerte(session, alerte_id) is None:
        raise HTTPException(404, "alerte introuvable")
    depot.donner_avis(session, alerte_id, cid, avis)
    session.commit()
