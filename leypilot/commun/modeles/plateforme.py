"""Tables de la plateforme (propriétaire : P5) : utilisateur, abonnement_push, journal_decision.

Un seul rôle sur la plateforme : le consultant. Il n'y a pas de compte « expert » ; c'est le
consultant qui valide les règles proposées.

``journal_decision`` est le journal G6 : on y ajoute des lignes, on ne les modifie jamais.
Un trigger refuse toute modification et toute suppression, en PostgreSQL comme en SQLite.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    DDL,
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column

from leypilot.commun.base import Base, maintenant


class Decision(StrEnum):
    """Les trois boutons de la décision G5."""

    ACCEPTER = "accepter"
    REPORTER = "reporter"
    REJETER = "rejeter"


class Utilisateur(Base):
    """Compte d'un consultant. Le mot de passe est stocké haché (scrypt), jamais en clair."""

    __tablename__ = "utilisateur"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    nom: Mapped[str] = mapped_column(String(200))
    mot_de_passe: Mapped[str] = mapped_column(String(300))
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)


class AbonnementPush(Base):
    """Abonnement Web Push d'un navigateur (un consultant peut en avoir plusieurs)."""

    __tablename__ = "abonnement_push"

    id: Mapped[int] = mapped_column(primary_key=True)
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateur.id"), index=True)
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)


class JournalDecision(Base):
    """Une décision du consultant sur une action proposée (G5), inscrite au journal (G6).

    ``action_id`` désigne la ligne de la table ``action`` du lot 4. Le libellé de l'action et le
    contexte (client, mesure, montant) sont recopiés : le journal reste lisible même si
    l'action change ensuite.
    """

    __tablename__ = "journal_decision"

    id: Mapped[int] = mapped_column(primary_key=True)
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateur.id"), index=True)
    action_id: Mapped[int | None] = mapped_column(Integer, index=True)
    action_libelle: Mapped[str] = mapped_column(String(500))
    contexte: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    decision: Mapped[Decision] = mapped_column(
        Enum(
            Decision,
            name="decision",
            native_enum=False,
            length=20,
            values_callable=lambda membres: [m.value for m in membres],
        )
    )
    motif: Mapped[str | None] = mapped_column(Text)
    reporter_au: Mapped[date | None] = mapped_column(Date)
    decide_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)


MESSAGE_JOURNAL = "journal_decision est non modifiable"

# PostgreSQL : une fonction et un trigger avant UPDATE ou DELETE (et TRUNCATE).
DDL_JOURNAL_POSTGRES = [
    f"""
    CREATE OR REPLACE FUNCTION journal_decision_non_modifiable() RETURNS trigger AS $$
    BEGIN
        RAISE EXCEPTION '{MESSAGE_JOURNAL}';
    END;
    $$ LANGUAGE plpgsql
    """,
    """
    CREATE TRIGGER journal_decision_ni_modif_ni_suppr
    BEFORE UPDATE OR DELETE ON journal_decision
    FOR EACH ROW EXECUTE FUNCTION journal_decision_non_modifiable()
    """,
    """
    CREATE TRIGGER journal_decision_pas_de_truncate
    BEFORE TRUNCATE ON journal_decision
    FOR EACH STATEMENT EXECUTE FUNCTION journal_decision_non_modifiable()
    """,
]

# SQLite (tests) : deux triggers qui annulent l'opération.
DDL_JOURNAL_SQLITE = [
    f"""
    CREATE TRIGGER journal_decision_pas_de_modif BEFORE UPDATE ON journal_decision
    BEGIN SELECT RAISE(ABORT, '{MESSAGE_JOURNAL}'); END
    """,
    f"""
    CREATE TRIGGER journal_decision_pas_de_suppr BEFORE DELETE ON journal_decision
    BEGIN SELECT RAISE(ABORT, '{MESSAGE_JOURNAL}'); END
    """,
]

DDL_JOURNAL_POSTGRES_SUPPRESSION = [
    "DROP TRIGGER IF EXISTS journal_decision_pas_de_truncate ON journal_decision",
    "DROP TRIGGER IF EXISTS journal_decision_ni_modif_ni_suppr ON journal_decision",
    "DROP FUNCTION IF EXISTS journal_decision_non_modifiable()",
]

# Le trigger est aussi posé quand les tables sont créées sans Alembic (tests, démo).
for _instruction in DDL_JOURNAL_POSTGRES:
    event.listen(
        JournalDecision.__table__,
        "after_create",
        DDL(_instruction).execute_if(dialect="postgresql"),
    )
for _instruction in DDL_JOURNAL_SQLITE:
    event.listen(
        JournalDecision.__table__,
        "after_create",
        DDL(_instruction).execute_if(dialect="sqlite"),
    )
