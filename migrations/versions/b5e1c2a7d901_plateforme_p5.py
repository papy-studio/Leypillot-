"""plateforme (P5) : utilisateur, abonnement_push, journal_decision non modifiable

Revision ID: b5e1c2a7d901
Revises: f800c6180500
Create Date: 2026-12-02 18:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from leypilot.commun.modeles.plateforme import (
    DDL_JOURNAL_POSTGRES,
    DDL_JOURNAL_POSTGRES_SUPPRESSION,
    DDL_JOURNAL_SQLITE,
)

# revision identifiers, used by Alembic.
revision: str = "b5e1c2a7d901"
down_revision: str | Sequence[str] | None = "f800c6180500"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "utilisateur",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("nom", sa.String(length=200), nullable=False),
        sa.Column("mot_de_passe", sa.String(length=300), nullable=False),
        sa.Column("actif", sa.Boolean(), nullable=False),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_utilisateur_email"), "utilisateur", ["email"], unique=True)
    op.create_table(
        "abonnement_push",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("utilisateur_id", sa.Integer(), nullable=False),
        sa.Column("endpoint", sa.String(length=1000), nullable=False),
        sa.Column("p256dh", sa.String(length=200), nullable=False),
        sa.Column("auth", sa.String(length=100), nullable=False),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["utilisateur_id"], ["utilisateur.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("endpoint"),
    )
    op.create_index(
        op.f("ix_abonnement_push_utilisateur_id"),
        "abonnement_push",
        ["utilisateur_id"],
        unique=False,
    )
    op.create_table(
        "journal_decision",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("utilisateur_id", sa.Integer(), nullable=False),
        sa.Column("action_id", sa.Integer(), nullable=True),
        sa.Column("action_libelle", sa.String(length=500), nullable=False),
        sa.Column("contexte", sa.JSON(), nullable=False),
        sa.Column(
            "decision",
            sa.Enum(
                "accepter", "reporter", "rejeter", name="decision", native_enum=False, length=20
            ),
            nullable=False,
        ),
        sa.Column("motif", sa.Text(), nullable=True),
        sa.Column("reporter_au", sa.Date(), nullable=True),
        sa.Column("decide_le", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["utilisateur_id"], ["utilisateur.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_journal_decision_action_id"), "journal_decision", ["action_id"], unique=False
    )
    op.create_index(
        op.f("ix_journal_decision_utilisateur_id"),
        "journal_decision",
        ["utilisateur_id"],
        unique=False,
    )
    # G6 : le journal refuse toute modification et toute suppression.
    dialecte = op.get_bind().dialect.name
    if dialecte == "postgresql":
        for instruction in DDL_JOURNAL_POSTGRES:
            op.execute(instruction)
    elif dialecte == "sqlite":
        for instruction in DDL_JOURNAL_SQLITE:
            op.execute(instruction)


def downgrade() -> None:
    """Downgrade schema."""
    if op.get_bind().dialect.name == "postgresql":
        for instruction in DDL_JOURNAL_POSTGRES_SUPPRESSION:
            op.execute(instruction)
    op.drop_index(op.f("ix_journal_decision_utilisateur_id"), table_name="journal_decision")
    op.drop_index(op.f("ix_journal_decision_action_id"), table_name="journal_decision")
    op.drop_table("journal_decision")
    op.drop_index(op.f("ix_abonnement_push_utilisateur_id"), table_name="abonnement_push")
    op.drop_table("abonnement_push")
    op.drop_index(op.f("ix_utilisateur_email"), table_name="utilisateur")
    op.drop_table("utilisateur")
