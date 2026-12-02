"""Décision du consultant (G5) et journal non modifiable (G6).

- ``POST /api/decisions`` : Accepter, Reporter ou Rejeter une action proposée.
  Le motif est obligatoire pour Reporter et Rejeter (choisi dans la liste ou saisi librement).
  Reporter demande une date future : l'action revient dans la liste du consultant à cette date
  (le lot 4 lit la dernière décision de chaque action).
- ``GET /api/journal`` : les décisions du consultant connecté, de la plus récente à la plus
  ancienne. Le journal ne propose ni modification ni suppression.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from leypilot.api.securite import ConsultantDep, SessionDep
from leypilot.commun.modeles.plateforme import Decision, JournalDecision

routeur = APIRouter(prefix="/api", tags=["décisions"])

# Motifs proposés à l'écran ; « Autre » ouvre la saisie libre.
MOTIFS = {
    Decision.REPORTER: [
        "J'attends le vote définitif du texte",
        "J'attends des informations du client",
        "Rendez-vous déjà prévu avec le client",
    ],
    Decision.REJETER: [
        "Le client n'est pas concerné",
        "Déjà traité avec le client",
        "Montant trop faible pour agir",
        "Le chiffrage me paraît faux",
    ],
}
REPORT_MAXIMUM = timedelta(days=365)


class NouvelleDecision(BaseModel):
    action_id: int | None = None
    action_libelle: str = Field(min_length=1, max_length=500)
    contexte: dict[str, str | int | float | None] = Field(default_factory=dict)
    decision: Decision
    motif: str | None = Field(default=None, max_length=2000)
    reporter_au: date | None = None

    @model_validator(mode="after")
    def coherente(self) -> NouvelleDecision:
        if self.motif is not None:
            self.motif = self.motif.strip() or None
        if self.decision in (Decision.REPORTER, Decision.REJETER) and not self.motif:
            raise ValueError("Un motif est obligatoire pour reporter ou rejeter une action.")
        if self.decision == Decision.REPORTER:
            if self.reporter_au is None:
                raise ValueError("Reporter demande une date de rappel.")
            aujourd_hui = date.today()
            if not aujourd_hui < self.reporter_au <= aujourd_hui + REPORT_MAXIMUM:
                raise ValueError("La date de rappel doit être dans les 12 prochains mois.")
        elif self.reporter_au is not None:
            raise ValueError("Une date de rappel n'a de sens que pour Reporter.")
        return self


class LigneJournal(BaseModel):
    id: int
    action_id: int | None
    action_libelle: str
    contexte: dict[str, object]
    decision: Decision
    motif: str | None
    reporter_au: date | None
    decide_le: datetime


@routeur.get("/decisions/motifs")
def motifs(_consultant: ConsultantDep) -> dict[str, list[str]]:
    return {decision.value: liste for decision, liste in MOTIFS.items()}


@routeur.post("/decisions", status_code=status.HTTP_201_CREATED)
def decider(
    nouvelle: NouvelleDecision, consultant: ConsultantDep, session: SessionDep
) -> LigneJournal:
    ligne = JournalDecision(
        utilisateur_id=consultant.id,
        action_id=nouvelle.action_id,
        action_libelle=nouvelle.action_libelle,
        contexte=dict(nouvelle.contexte),
        decision=nouvelle.decision,
        motif=nouvelle.motif,
        reporter_au=nouvelle.reporter_au,
    )
    session.add(ligne)
    session.commit()
    return _ligne(ligne)


@routeur.get("/journal")
def journal(
    consultant: ConsultantDep, session: SessionDep, limite: int = 200
) -> list[LigneJournal]:
    if not 1 <= limite <= 1000:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "limite entre 1 et 1000.")
    lignes = session.scalars(
        select(JournalDecision)
        .where(JournalDecision.utilisateur_id == consultant.id)
        .order_by(JournalDecision.decide_le.desc(), JournalDecision.id.desc())
        .limit(limite)
    )
    return [_ligne(ligne) for ligne in lignes]


def _ligne(ligne: JournalDecision) -> LigneJournal:
    return LigneJournal(
        id=ligne.id,
        action_id=ligne.action_id,
        action_libelle=ligne.action_libelle,
        contexte=dict(ligne.contexte),
        decision=ligne.decision,
        motif=ligne.motif,
        reporter_au=ligne.reporter_au,
        decide_le=ligne.decide_le,
    )
