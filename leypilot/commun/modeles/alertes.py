"""Modèles SQLAlchemy du lot 4 « Alerter et agir » (tables dont P4 est propriétaire).

Tables : parametres_consultant, alerte, lecture_alerte, avis_alerte, action_type, action.

Clés étrangères vers les tables des autres lots (jamais recréées ici) :
    utilisateur.id  (lot 5)      client.id  (lot 3)      mesure.id  (lot 2, entier)

Il n'y a qu'un seul rôle, le consultant : pas de rôle « expert ».
La RLS, les triggers et les rôles PostgreSQL ne se déclarent pas en SQLAlchemy :
ils sont dans la migration ``migrations/versions/20261203_lot4_alertes.py``.
Toute modification de colonne ici doit être répercutée dans cette migration.

Hypothèse à vérifier : ``Base`` est la base déclarative commune du projet, tenue
par P5 (``leypilot/commun/modeles/base.py``). Adapter l'import si elle est ailleurs.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    ARRAY,
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from leypilot.commun.base import Base

# JSON sous SQLite (tests), JSONB / text[] sous PostgreSQL, comme dans la migration.
JSON_PG = JSON().with_variant(JSONB(), "postgresql")
LISTE_TEXTE = JSON().with_variant(ARRAY(Text), "postgresql")
# BIGINT en PostgreSQL ; INTEGER en SQLite, seul type auto-incrémenté par SQLite (tests).
IDENTIFIANT = BigInteger().with_variant(Integer(), "sqlite")
DISPOSITIFS = ("CIR", "CII", "JEI")


class ParametresConsultantOrm(Base):
    """Seuils réglables par chaque consultant (une ligne par consultant)."""

    __tablename__ = "parametres_consultant"
    __table_args__ = (
        CheckConstraint("seuil_score BETWEEN 0 AND 100", name="ck_param_seuil_score"),
        CheckConstraint("seuil_urgence_eur >= 0", name="ck_param_seuil_urgence"),
        CheckConstraint("delai_urgence_jours BETWEEN 1 AND 365", name="ck_param_delai_urgence"),
        CheckConstraint("montant_reference_eur > 0", name="ck_param_montant_ref"),
        CheckConstraint(
            "max_alertes_par_jour IS NULL OR max_alertes_par_jour >= 1", name="ck_param_max_jour"
        ),
        # ck_param_dispositifs (dispositifs_suivis <@ ARRAY[...]) : posée par la migration,
        # sous PostgreSQL seulement ; la validation Pydantic couvre les deux bases.
        CheckConstraint("relance_heures BETWEEN 1 AND 168", name="ck_param_relance_h"),
        CheckConstraint("nb_relances_max BETWEEN 0 AND 10", name="ck_param_nb_relances"),
    )

    consultant_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("utilisateur.id", ondelete="CASCADE"), primary_key=True
    )
    seuil_score: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="40")
    seuil_urgence_eur: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, server_default="50000"
    )
    delai_urgence_jours: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default="60"
    )
    montant_reference_eur: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, server_default="100000"
    )
    max_alertes_par_jour: Mapped[int | None] = mapped_column(SmallInteger)
    dispositifs_suivis: Mapped[list[str]] = mapped_column(
        LISTE_TEXTE, nullable=False, default=lambda: list(DISPOSITIFS)
    )
    inclure_sans_client: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    relance_heures: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="24")
    nb_relances_max: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="2")
    mis_a_jour_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AlerteOrm(Base):
    """Une alerte par (consultant, mesure, phase) ; chaque nouvelle étape la met à jour."""

    __tablename__ = "alerte"
    __table_args__ = (
        UniqueConstraint("consultant_id", "mesure_id", "phase", name="uq_alerte_regroupement"),
        CheckConstraint("phase IN ('changement', 'impact')", name="ck_alerte_phase"),
        CheckConstraint("niveau IN ('information', 'urgent')", name="ck_alerte_niveau"),
        CheckConstraint("score BETWEEN 0 AND 100", name="ck_alerte_score"),
        Index("idx_alerte_consultant", "consultant_id", "mis_a_jour_le"),
    )

    id: Mapped[int] = mapped_column(IDENTIFIANT, primary_key=True, autoincrement=True)
    consultant_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("utilisateur.id"), nullable=False
    )
    mesure_id: Mapped[int] = mapped_column(Integer, ForeignKey("mesure.id"), nullable=False)
    phase: Mapped[str] = mapped_column(Text, nullable=False)
    niveau: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    statut_mesure: Mapped[str] = mapped_column(Text, nullable=False)
    aide_exposee_eur: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, server_default="0"
    )
    ecart_eur: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2)
    )  # somme des écarts chiffrés par P3
    nb_clients: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    clients_concernes: Mapped[list] = mapped_column(
        JSON_PG, nullable=False, server_default=text("'[]'")
    )
    jours_restants: Mapped[int | None] = mapped_column(Integer)
    titre: Mapped[str] = mapped_column(Text, nullable=False)
    resume: Mapped[str | None] = mapped_column(Text)
    detail_score: Mapped[dict] = mapped_column(JSON_PG, nullable=False, server_default=text("'{}'"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    nb_relances: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    derniere_relance_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cree_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    mis_a_jour_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LectureAlerteOrm(Base):
    """Suivi de lecture : quelle version de l'alerte a été lue."""

    __tablename__ = "lecture_alerte"

    alerte_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("alerte.id", ondelete="CASCADE"), primary_key=True
    )
    consultant_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("utilisateur.id"), primary_key=True
    )
    version_lue: Mapped[int] = mapped_column(Integer, nullable=False)
    lu_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AvisAlerteOrm(Base):
    """« Utile » / « Pas utile » (+ motif obligatoire si pas utile)."""

    __tablename__ = "avis_alerte"
    __table_args__ = (
        CheckConstraint(
            "motif IN ('deja_connu', 'client_non_concerne', 'montant_trop_faible', "
            "'trop_tot', 'information_erronee', 'autre')",
            name="ck_avis_motif",
        ),
        CheckConstraint("utile OR motif IS NOT NULL", name="ck_motif_si_pas_utile"),
    )

    alerte_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("alerte.id", ondelete="CASCADE"), primary_key=True
    )
    consultant_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("utilisateur.id"), primary_key=True
    )
    utile: Mapped[bool] = mapped_column(Boolean, nullable=False)
    motif: Mapped[str | None] = mapped_column(Text)
    commentaire: Mapped[str | None] = mapped_column(Text)
    donne_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ActionTypeOrm(Base):
    """Catalogue des actions types (G4). Les emplacements {montant}, {delai}, {client},
    {dispositif} sont remplis de façon déterministe : le LLM ne produit jamais le montant."""

    __tablename__ = "action_type"
    __table_args__ = (
        CheckConstraint("priorite_defaut BETWEEN 0 AND 100", name="ck_action_type_priorite"),
    )

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    libelle: Mapped[str] = mapped_column(Text, nullable=False)
    declencheur: Mapped[str] = mapped_column(Text, nullable=False)
    gabarit: Mapped[str] = mapped_column(Text, nullable=False)
    priorite_defaut: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="50")
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class ActionOrm(Base):
    """Action proposée sur un client suite à une alerte.

    Pas de colonne « statut » : la décision du consultant (Accepter / Reporter / Rejeter)
    est enregistrée dans ``journal_decision`` (lot 5) avec ``action_id``. L'état d'une action
    est sa DERNIÈRE décision (voir ``depot.lister_actions``). Une seule source de vérité.
    """

    __tablename__ = "action"
    __table_args__ = (
        CheckConstraint("score_priorite BETWEEN 0 AND 100", name="ck_action_score"),
        Index("idx_action_consultant", "consultant_id"),
    )

    id: Mapped[int] = mapped_column(IDENTIFIANT, primary_key=True, autoincrement=True)
    alerte_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("alerte.id", ondelete="CASCADE"), nullable=False
    )
    client_id: Mapped[int] = mapped_column(Integer, ForeignKey("client.id"), nullable=False)
    consultant_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("utilisateur.id"), nullable=False
    )
    action_type: Mapped[str] = mapped_column(Text, ForeignKey("action_type.code"), nullable=False)
    texte: Mapped[str] = mapped_column(Text, nullable=False)
    score_priorite: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, server_default="0"
    )
    echeance: Mapped[date | None] = mapped_column(Date)
    cree_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
