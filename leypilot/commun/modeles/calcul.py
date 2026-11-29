"""Tables du lot 3 (propriétaire : P3) : regle_proposee et calcul.
Les autres lots les lisent sans les modifier. Schéma à valider par P5."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from leypilot.commun.base import Base, maintenant

MONTANT = Numeric(14, 2)  # euros, au centime
VALEUR = Numeric(14, 4)  # un taux (0.2000) ou un montant (400000.0000)


class RegleProposee(Base):
    """Brouillon de règle tiré d'une mesure (M3), en attente de l'expert (M4)."""

    __tablename__ = "regle_proposee"

    id: Mapped[int] = mapped_column(primary_key=True)
    mesure_id: Mapped[int] = mapped_column(ForeignKey("mesure.id"), index=True)
    dispositif: Mapped[str] = mapped_column(String(10))
    parametre: Mapped[str] = mapped_column(String(100))
    ancienne_valeur: Mapped[Decimal] = mapped_column(VALEUR)
    nouvelle_valeur: Mapped[Decimal] = mapped_column(VALEUR)
    date_effet: Mapped[date] = mapped_column(Date)
    citation: Mapped[str] = mapped_column(Text)
    brouillon_json: Mapped[dict] = mapped_column(JSON, default=dict)
    statut: Mapped[str] = mapped_column(String(20), default="brouillon", index=True)
    # brouillon | validee | corrigee | rejetee
    expert_id: Mapped[int | None]  # lien vers la table utilisateur de P5, plus tard
    commentaire: Mapped[str | None] = mapped_column(Text)
    commit_git: Mapped[str | None] = mapped_column(String(40))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    valide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Calcul(Base):
    """Un chiffrage « loi actuelle contre réforme » pour un client et une mesure (M2, M5, M6).
    Lu par P4 (montants, statut) et P5 (trace)."""

    __tablename__ = "calcul"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[int] = mapped_column(index=True)  # lien vers la table client, plus tard
    mesure_id: Mapped[int] = mapped_column(ForeignKey("mesure.id"), index=True)
    dispositif: Mapped[str] = mapped_column(String(10))
    exercice: Mapped[int]
    aide_loi_actuelle: Mapped[Decimal | None] = mapped_column(MONTANT)
    aide_reforme: Mapped[Decimal | None] = mapped_column(MONTANT)
    ecart: Mapped[Decimal | None] = mapped_column(MONTANT)
    statut: Mapped[str] = mapped_column(String(20), index=True)  # ok | en_attente | impossible
    motif: Mapped[str | None] = mapped_column(Text)
    provisoire: Mapped[bool] = mapped_column(Boolean, default=False)
    champs_manquants: Mapped[list[str]] = mapped_column(JSON, default=list)
    trace_json: Mapped[dict] = mapped_column(JSON, default=dict)
    entrees_json: Mapped[dict] = mapped_column(JSON, default=dict)
    mesure_json: Mapped[dict] = mapped_column(JSON, default=dict)
    empreinte_regles: Mapped[str] = mapped_column(String(64))
    version_moteur: Mapped[str] = mapped_column(String(20))
    empreinte: Mapped[str] = mapped_column(String(64), unique=True)
    calcule_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
