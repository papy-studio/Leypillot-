"""lot 2 : table version_mesure, valeurs de la mesure, résumé en attente

Revision ID: 06a11670a5d1
Revises: f800c6180500
Create Date: 2026-12-02 13:50:02.091751

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "06a11670a5d1"
down_revision: str | Sequence[str] | None = "f800c6180500"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "version_mesure",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("mesure_id", sa.Integer(), nullable=False),
        sa.Column("changement_id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column(
            "evenement",
            sa.Enum(
                "depot",
                "adoption",
                "adoption_amendement",
                "publication",
                "entree_en_vigueur",
                "rejet",
                "suppression",
                "censure",
                name="evenement",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("date_document", sa.Date(), nullable=False),
        sa.Column("methode", sa.String(length=20), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("changement_json", sa.Text(), nullable=False),
        sa.Column("rattache_le", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["mesure_id"], ["mesure.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("changement_id"),
    )
    op.create_index(
        op.f("ix_version_mesure_document_id"), "version_mesure", ["document_id"], unique=False
    )
    op.create_index(
        op.f("ix_version_mesure_mesure_id"), "version_mesure", ["mesure_id"], unique=False
    )
    op.add_column("mesure", sa.Column("ancienne_valeur", sa.String(length=200), nullable=True))
    op.add_column("mesure", sa.Column("nouvelle_valeur", sa.String(length=200), nullable=True))
    # Valeurs par défaut pour les lignes déjà présentes en base.
    op.add_column(
        "mesure",
        sa.Column("conditions", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column(
        "resume",
        sa.Column("en_attente", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(op.f("ix_resume_en_attente"), "resume", ["en_attente"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_resume_en_attente"), table_name="resume")
    op.drop_column("resume", "en_attente")
    op.drop_column("mesure", "conditions")
    op.drop_column("mesure", "nouvelle_valeur")
    op.drop_column("mesure", "ancienne_valeur")
    op.drop_index(op.f("ix_version_mesure_mesure_id"), table_name="version_mesure")
    op.drop_index(op.f("ix_version_mesure_document_id"), table_name="version_mesure")
    op.drop_table("version_mesure")
