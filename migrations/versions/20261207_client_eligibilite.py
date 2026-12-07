"""client : réponses du test d'éligibilité (CIR, CII, JEI)

Le bouton « Ajouter un client » de l'écran Clients enregistre, en plus de la taille de
l'entreprise, ce qu'il faut pour tester son éligibilité aux trois dispositifs : régime
d'imposition, total des charges déductibles (part de recherche de la JEI), détention du
capital, création nouvelle, jeune entreprise universitaire. Le résultat du test est
gardé tel qu'il a été montré au consultant (colonne ``eligibilite``, JSON).

Revision ID: 20261207_client_eligibilite
Revises: 20261206_valeurs_mesure
"""

import sqlalchemy as sa
from alembic import op

revision = "20261207_client_eligibilite"
down_revision = "20261206_valeurs_mesure"
branch_labels = None
depends_on = None

BOOLEENS = (
    "regime_reel",
    "capital_personnes_physiques",
    "creation_nouvelle",
    "dirigee_par_chercheurs",
)


def upgrade() -> None:
    op.add_column("client", sa.Column("charges_deductibles_eur", sa.Numeric(14, 2), nullable=True))
    for colonne in BOOLEENS:
        op.add_column("client", sa.Column(colonne, sa.Boolean(), nullable=True))
    op.add_column("client", sa.Column("eligibilite", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("client", "eligibilite")
    for colonne in reversed(BOOLEENS):
        op.drop_column("client", colonne)
    op.drop_column("client", "charges_deductibles_eur")
