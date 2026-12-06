"""mesure : ancienne et nouvelle valeur en texte libre

Vu le 6 décembre 2026 sur les amendements réels du PLF 2027 : un amendement peut
remplacer toute une phrase (« les mots … sont remplacés par … »), au-delà des
200 caractères prévus. L'insertion échouait et le changement était perdu.

Revision ID: 20261206_valeurs_mesure
Revises: 20261203_lot4_alertes
"""

import sqlalchemy as sa
from alembic import op

revision = "20261206_valeurs_mesure"
down_revision = "20261203_lot4_alertes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for colonne in ("ancienne_valeur", "nouvelle_valeur"):
        op.alter_column(
            "mesure", colonne, type_=sa.Text(), existing_type=sa.String(200), existing_nullable=True
        )


def downgrade() -> None:
    for colonne in ("ancienne_valeur", "nouvelle_valeur"):
        op.alter_column(
            "mesure", colonne, type_=sa.String(200), existing_type=sa.Text(), existing_nullable=True
        )
