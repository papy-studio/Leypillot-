"""Tables du profil client (lot 3, S4, propriétaire : P3) : client et client_dispositif.
Colonnes alignées sur le schéma du lot 4 (P4 les lit). Dictionnaire de données :
docs/conception/lot3_dictionnaire_client.md."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from leypilot.commun.base import Base, maintenant

MONTANT = Numeric(14, 2)


class Client(Base):
    """Une entreprise suivie par un consultant Leyton."""

    __tablename__ = "client"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)  # ex. « CLI-B »
    consultant_id: Mapped[int] = mapped_column(ForeignKey("utilisateur.id"), index=True)
    raison_sociale: Mapped[str] = mapped_column(String(200))
    siren: Mapped[str | None] = mapped_column(String(9), unique=True)
    taille: Mapped[str | None] = mapped_column(String(3))  # TPE | PME | ETI | GE
    effectif: Mapped[int | None]
    chiffre_affaires_eur: Mapped[Decimal | None] = mapped_column(MONTANT)
    total_bilan_eur: Mapped[Decimal | None] = mapped_column(MONTANT)
    date_creation: Mapped[date | None] = mapped_column(Date)  # JEI : âge < 8 ans
    secteur_naf: Mapped[str | None] = mapped_column(String(6))  # ex. « 62.01Z »
    cloture_exercice: Mapped[str] = mapped_column(String(5), default="12-31")  # MM-JJ
    # Test d'éligibilité (bouton « Ajouter un client ») : None = pas renseigné.
    charges_deductibles_eur: Mapped[Decimal | None] = mapped_column(MONTANT)  # JEI, 3°
    regime_reel: Mapped[bool | None] = mapped_column(Boolean)  # CIR et CII : imposée au réel
    capital_personnes_physiques: Mapped[bool | None] = mapped_column(Boolean)  # JEI, 4°
    creation_nouvelle: Mapped[bool | None] = mapped_column(Boolean)  # JEI, 5°
    dirigee_par_chercheurs: Mapped[bool | None] = mapped_column(Boolean)  # JEI, 3° b
    eligibilite: Mapped[dict | None] = mapped_column(JSON)  # résultat montré au consultant
    profil_complet: Mapped[bool] = mapped_column(
        Computed(
            "taille IS NOT NULL AND effectif IS NOT NULL "
            "AND chiffre_affaires_eur IS NOT NULL AND date_creation IS NOT NULL",
            persisted=True,
        )
    )
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    mis_a_jour_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=maintenant, onupdate=maintenant
    )


class ClientDispositif(Base):
    """Ce que le client a déclaré pour un dispositif et une année (donnée client,
    jamais un montant calculé). aide_declaree_eur sert d'« aide exposée » au lot 4."""

    __tablename__ = "client_dispositif"

    client_id: Mapped[int] = mapped_column(
        ForeignKey("client.id", ondelete="CASCADE"), primary_key=True
    )
    dispositif: Mapped[str] = mapped_column(String(10), primary_key=True)  # CIR | CII | JEI
    annee: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    depenses_eligibles_eur: Mapped[Decimal | None] = mapped_column(MONTANT)
    taux_applique: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    aide_declaree_eur: Mapped[Decimal | None] = mapped_column(MONTANT)
