"""Mesures suivies par le lot 2, en lecture seule (``/api/mesures``)."""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select

from leypilot.api.securite import ConsultantDep, SessionDep
from leypilot.commun.modeles.mesure import Mesure, ResumeMesure

routeur = APIRouter(prefix="/api/mesures", tags=["mesures"])


class Resume(BaseModel):
    texte: str
    citation: str
    a_verifier: bool
    cree_le: datetime


class Etape(BaseModel):
    de_statut: str | None
    vers_statut: str
    evenement: str
    date_evenement: date


class MesureResumee(BaseModel):
    id: int
    dispositif: str
    article_vise: str
    parametre: str
    statut: str
    date_entree_vigueur: date | None
    nature_date: str | None
    a_revoir: bool
    resume: Resume | None


class MesureDetaillee(MesureResumee):
    dossier_legislatif: str | None
    numeros_amendement: list[str]
    nor: str | None
    eli: str | None
    date_publication: date | None
    clause_entree_vigueur: str | None
    etapes: list[Etape]


@routeur.get("")
def lister(
    _consultant: ConsultantDep,
    session: SessionDep,
    statut: str | None = None,
    dispositif: str | None = None,
) -> list[MesureResumee]:
    requete = select(Mesure).order_by(Mesure.maj_le.desc())
    if statut:
        requete = requete.where(Mesure.statut == statut)
    if dispositif:
        requete = requete.where(Mesure.dispositif == dispositif)
    return [_resumee(mesure) for mesure in session.scalars(requete)]


@routeur.get("/{mesure_id}")
def detailler(mesure_id: int, _consultant: ConsultantDep, session: SessionDep) -> MesureDetaillee:
    mesure = session.get(Mesure, mesure_id)
    if mesure is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mesure introuvable.")
    return MesureDetaillee(
        **_resumee(mesure).model_dump(),
        dossier_legislatif=mesure.dossier_legislatif,
        numeros_amendement=list(mesure.numeros_amendement),
        nor=mesure.nor,
        eli=mesure.eli,
        date_publication=mesure.date_publication,
        clause_entree_vigueur=mesure.clause_entree_vigueur,
        etapes=[
            Etape(
                de_statut=t.de_statut,
                vers_statut=t.vers_statut,
                evenement=t.evenement,
                date_evenement=t.date_evenement,
            )
            for t in sorted(mesure.transitions, key=lambda t: (t.date_evenement, t.id))
        ],
    )


def _resumee(mesure: Mesure) -> MesureResumee:
    return MesureResumee(
        id=mesure.id,
        dispositif=mesure.dispositif,
        article_vise=mesure.article_vise,
        parametre=mesure.parametre,
        statut=mesure.statut,
        date_entree_vigueur=mesure.date_entree_vigueur,
        nature_date=mesure.nature_date,
        a_revoir=mesure.a_revoir,
        resume=_dernier_resume(mesure),
    )


def _dernier_resume(mesure: Mesure) -> Resume | None:
    resumes: list[ResumeMesure] = sorted(mesure.resumes, key=lambda r: (r.cree_le, r.id))
    if not resumes:
        return None
    dernier = resumes[-1]
    return Resume(
        texte=dernier.texte,
        citation=dernier.citation,
        a_verifier=dernier.a_verifier,
        cree_le=dernier.cree_le,
    )
