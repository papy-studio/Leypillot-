"""Tables du lot 3 (propriétaire : P3) : impact, calcul et regle_proposee.
Les autres lots les lisent sans les modifier. Schéma à valider par P5."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from leypilot.commun.base import Base, maintenant

MONTANT = Numeric(14, 2)  # euros, au centime
VALEUR = Numeric(14, 4)  # un taux (0.2000) ou un montant (400000.0000)


class RegleProposee(Base):
    """Brouillon de règle tiré d'une mesure (M3), en attente de validation par un consultant (M4).
    Noms des colonnes : ceux du MLD (docs/conception/04_mld.md)."""

    __tablename__ = "regle_proposee"

    id: Mapped[int] = mapped_column(primary_key=True)
    mesure_id: Mapped[int] = mapped_column(ForeignKey("mesure.id"), index=True)
    consultant_id: Mapped[
        int | None
    ]  # qui a validé ; clé vers utilisateur.id quand P5 aura la table
    dispositif: Mapped[str] = mapped_column(String(10))
    parametre_openfisca: Mapped[str] = mapped_column(String(100))  # clé du YAML, ex. « taux »
    ancienne_valeur: Mapped[Decimal] = mapped_column(VALEUR)
    nouvelle_valeur: Mapped[Decimal] = mapped_column(VALEUR)
    date_effet: Mapped[date] = mapped_column(Date)
    citation: Mapped[str] = mapped_column(Text)
    reference_legifrance: Mapped[str | None] = mapped_column(String(500))
    brouillon_json: Mapped[dict] = mapped_column(JSON, default=dict)
    statut: Mapped[str] = mapped_column(String(20), default="en_attente", index=True)
    # en_attente | validee | corrigee | rejetee (voir docs/conception/07_etats.md)
    motif_validation: Mapped[str | None] = mapped_column(Text)
    commit_git: Mapped[str | None] = mapped_column(String(40))
    proposee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    traitee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Impact(Base):
    """Ce qu'une mesure change pour un client (M2). Une seule ligne par (mesure, client),
    mise à jour à chaque nouveau chiffrage. Lue par P4 (alertes, actions)."""

    __tablename__ = "impact"
    __table_args__ = (UniqueConstraint("mesure_id", "client_id", name="uq_impact"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    mesure_id: Mapped[int] = mapped_column(ForeignKey("mesure.id"), index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("client.id"), index=True)
    piste_dispositif: Mapped[str | None] = mapped_column(String(10))  # piste G3, plus tard
    aide_exposee: Mapped[Decimal | None] = mapped_column(MONTANT)  # aide avec la loi actuelle
    ecart: Mapped[Decimal | None] = mapped_column(MONTANT)  # aide perdue (positif) ou gagnée
    statut_chiffrage: Mapped[str] = mapped_column(String(20), index=True)
    # ok | a_verifier | non_concerne | en_attente | impossible
    profil_incomplet: Mapped[bool] = mapped_column(Boolean, default=False)
    piste_gain_net: Mapped[Decimal | None] = mapped_column(MONTANT)  # piste G3, plus tard
    calcule_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)


class Calcul(Base):
    """Un scénario chiffré (« loi_actuelle » ou « reforme ») d'un impact (M5, M6).
    Garde tout ce qu'il faut pour rejouer le calcul à l'identique. Lu par P5 (trace)."""

    __tablename__ = "calcul"
    __table_args__ = (UniqueConstraint("empreinte", "scenario", name="uq_calcul"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    impact_id: Mapped[int] = mapped_column(ForeignKey("impact.id"), index=True)
    scenario: Mapped[str] = mapped_column(String(20))  # loi_actuelle | reforme
    entrees: Mapped[dict] = mapped_column(JSON, default=dict)
    # profil, mesure, exercice et règles utilisées : de quoi rejouer même si le YAML change
    resultat: Mapped[Decimal | None] = mapped_column(MONTANT)  # None si pas chiffrable
    trace: Mapped[dict] = mapped_column(JSON, default=dict)  # étapes, statut, motif
    commit_regles: Mapped[str | None] = mapped_column(String(40))
    version_moteur: Mapped[str] = mapped_column(String(20))
    empreinte: Mapped[str] = mapped_column(String(64), index=True)
    calcule_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
