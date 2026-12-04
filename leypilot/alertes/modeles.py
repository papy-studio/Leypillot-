"""Contrats de données du lot 4 « Alerter et agir ».

- ``MesureEntrante`` : une ligne de la table ``mesure`` du lot 2 (id entier).
- ``ExpositionClient`` : une ligne de la table ``impact`` du lot 3 (montants chiffrés
  par P3), rattachée à son consultant via ``client``.
- ``ParametresConsultant`` : seuils réglables par chaque consultant.
- ``AlerteCalculee`` : ce que le lot 4 ÉCRIT dans la table ``alerte``
  et transmet à P5 (notifications, liste de la semaine).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Dispositif = Literal["CIR", "CII", "JEI"]
Phase = Literal["changement", "impact"]
Niveau = Literal["information", "urgent"]
MotifPasUtile = Literal[
    "deja_connu",
    "client_non_concerne",
    "montant_trop_faible",
    "trop_tot",
    "information_erronee",
    "autre",
]


class MesureEntrante(BaseModel):
    """Mesure transmise par P2 (dispositif, paramètre, statut, date, résumé)."""

    model_config = ConfigDict(extra="ignore")

    id: int
    dispositif: Dispositif
    parametre: str
    ancienne_valeur: float | str | None = None
    nouvelle_valeur: float | str | None = None
    statut: str
    date_entree_vigueur: date | None = None
    date_certaine: bool = False
    resume: str | None = None
    a_verifier: bool = False

    @field_validator("statut")
    @classmethod
    def _statut_minuscule(cls, v: str) -> str:
        return v.strip().lower()


class ExpositionClient(BaseModel):
    """Impact d'une mesure sur un client (table ``impact`` du lot 3)."""

    consultant_id: int
    mesure_id: int
    client_id: int
    raison_sociale: str
    aide_exposee_eur: Decimal = Decimal("0")
    ecart_eur: Decimal | None = None  # None tant que P3 n'a pas chiffré
    profil_complet: bool = True


class ParametresConsultant(BaseModel):
    """Seuils d'un consultant. Valeurs par défaut = ``DEFAULT`` du SQL."""

    consultant_id: int
    seuil_score: int = Field(default=40, ge=0, le=100)
    seuil_urgence_eur: Decimal = Field(default=Decimal("50000"), ge=0)
    delai_urgence_jours: int = Field(default=60, ge=1, le=365)
    montant_reference_eur: Decimal = Field(default=Decimal("100000"), gt=0)
    max_alertes_par_jour: int | None = Field(default=None, ge=1)
    dispositifs_suivis: list[Dispositif] = Field(default_factory=lambda: ["CIR", "CII", "JEI"])
    inclure_sans_client: bool = False
    relance_heures: int = Field(default=24, ge=1, le=168)
    nb_relances_max: int = Field(default=2, ge=0, le=10)


class ParametresConsultantMaj(BaseModel):
    """Corps de la requête PATCH : seuls les champs fournis sont modifiés."""

    model_config = ConfigDict(extra="forbid")

    seuil_score: int | None = Field(default=None, ge=0, le=100)
    seuil_urgence_eur: Decimal | None = Field(default=None, ge=0)
    delai_urgence_jours: int | None = Field(default=None, ge=1, le=365)
    montant_reference_eur: Decimal | None = Field(default=None, gt=0)
    max_alertes_par_jour: int | None = Field(default=None, ge=1)
    dispositifs_suivis: list[Dispositif] | None = None
    inclure_sans_client: bool | None = None
    relance_heures: int | None = Field(default=None, ge=1, le=168)
    nb_relances_max: int | None = Field(default=None, ge=0, le=10)


class ClientConcerne(BaseModel):
    client_id: int
    raison_sociale: str
    aide_exposee_eur: Decimal
    ecart_eur: Decimal | None = None
    profil_complet: bool = True


class AlerteCalculee(BaseModel):
    """Alerte produite par le moteur, prête à être enregistrée (upsert)."""

    consultant_id: int
    mesure_id: int
    phase: Phase = "changement"
    niveau: Niveau
    score: float
    statut_mesure: str
    aide_exposee_eur: Decimal
    ecart_eur: Decimal | None = None  # somme des écarts chiffrés par P3 (None si aucun)
    nb_clients: int
    clients_concernes: list[ClientConcerne]
    jours_restants: int | None
    titre: str
    resume: str | None
    detail_score: dict
    est_mise_a_jour: bool = False  # True = nouvelle étape d'une alerte existante


class AvisAlerte(BaseModel):
    utile: bool
    motif: MotifPasUtile | None = None
    commentaire: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _motif_obligatoire_si_pas_utile(self) -> AvisAlerte:
        if not self.utile and self.motif is None:
            raise ValueError("un motif est obligatoire quand l'alerte est jugée « Pas utile »")
        return self
