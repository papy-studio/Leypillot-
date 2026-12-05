"""réunit les migrations des lots 2, 3 et 5 ; consultant_id du lot 3 → utilisateur

Les lots 2 (06a11670a5d1 → b5e1c2a7d901, plateforme) et 3 (a3b1c2d3e4f5) partaient
tous deux de f800c6180500 : deux têtes, et ``alembic upgrade head`` échouait. Cette
migration les réunit et ajoute les clés étrangères que le lot 3 attendait de la
plateforme (``client.consultant_id`` et ``regle_proposee.consultant_id``).

Sous SQLite, les clés ne sont pas ajoutées : il faudrait recopier ``client``, ce
qu'Alembic ne sait pas faire avec sa colonne calculée ``profil_complet``. SQLite ne
sert qu'aux tests (tables créées par ``create_all``, clés comprises) ; la production
est sous PostgreSQL.

Revision ID: c4f7d2e9a1b3
Revises: b5e1c2a7d901, a3b1c2d3e4f5
Create Date: 2026-12-04 10:00:00

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4f7d2e9a1b3"
down_revision: str | Sequence[str] | None = ("b5e1c2a7d901", "a3b1c2d3e4f5")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CLES = (
    ("client", "fk_client_consultant_id_utilisateur"),
    ("regle_proposee", "fk_regle_proposee_consultant_id_utilisateur"),
)


def _sqlite() -> bool:
    return op.get_bind().dialect.name == "sqlite"


def upgrade() -> None:
    """Upgrade schema."""
    if _sqlite():
        return
    for table, nom in CLES:
        op.create_foreign_key(nom, table, "utilisateur", ["consultant_id"], ["id"])


def downgrade() -> None:
    """Downgrade schema."""
    if _sqlite():
        return
    for table, nom in reversed(CLES):
        op.drop_constraint(nom, table, type_="foreignkey")
