"""Supervision : état de la collecte de chaque source (``/api/supervision/collecte``).

C'est la destination des alertes techniques du lot 1 : une source en échec, avec un écart
de complétude, ou sans passage depuis plus de 36 heures est signalée dans l'interface
(écran Paramètres, carte « Sources de veille »).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from leypilot.api.securite import ConsultantDep, SessionDep
from leypilot.collecte.sources.base import Source
from leypilot.commun.modeles.collecte import ExecutionCollecte

routeur = APIRouter(prefix="/api/supervision", tags=["supervision"])

SANS_NOUVELLES = timedelta(hours=36)


class EtatSource(BaseModel):
    source: str
    dernier_passage: datetime | None
    statut: str | None
    message: str | None
    nb_manquants: int | None
    alerte: str | None  # phrase à afficher, ou None si tout va bien


@routeur.get("/collecte")
def etat_collecte(_consultant: ConsultantDep, session: SessionDep) -> list[EtatSource]:
    return etats_sources(session, datetime.now(UTC))


def etats_sources(session: Session, maintenant: datetime) -> list[EtatSource]:
    """État de chaque source d'après son dernier passage dans ``execution_collecte``."""
    derniers = (
        select(ExecutionCollecte.source, func.max(ExecutionCollecte.id).label("id"))
        .group_by(ExecutionCollecte.source)
        .subquery()
    )
    executions = {
        e.source: e
        for e in session.scalars(
            select(ExecutionCollecte).join(derniers, ExecutionCollecte.id == derniers.c.id)
        )
    }
    # source-demo n'apparaît que si elle a déjà été lue (démonstration seulement).
    return [
        _etat(source, executions.get(source), maintenant)
        for source in Source
        if source != Source.DEMO or source in executions
    ]


def _etat(source: Source, execution: ExecutionCollecte | None, maintenant: datetime) -> EtatSource:
    if execution is None:
        return EtatSource(
            source=source,
            dernier_passage=None,
            statut=None,
            message=None,
            nb_manquants=None,
            alerte="Aucune collecte enregistrée pour cette source.",
        )
    passage = execution.fin or execution.debut
    if passage.tzinfo is None:  # SQLite rend des dates sans fuseau
        passage = passage.replace(tzinfo=UTC)
    alerte = None
    if execution.statut == "echec":
        alerte = f"Dernière collecte en échec : {execution.message or 'erreur inconnue'}."
    elif execution.statut == "ecart":
        alerte = f"Écart de complétude : {execution.nb_manquants or 0} texte(s) manquant(s)."
    elif maintenant - passage > SANS_NOUVELLES:
        alerte = "Pas de collecte depuis plus de 36 heures."
    return EtatSource(
        source=source,
        dernier_passage=passage,
        statut=execution.statut,
        message=execution.message,
        nb_manquants=execution.nb_manquants,
        alerte=alerte,
    )
