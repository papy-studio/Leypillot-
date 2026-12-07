"""Ajout d'un client et test d'éligibilité (bouton « Ajouter un client », écran Clients).

- ``POST /api/portefeuille/eligibilite`` : teste un profil d'entreprise, sans rien
  enregistrer (CIR, CII, JEI ; voir ``leypilot.calcul.eligibilite``) ;
- ``POST /api/portefeuille/clients`` : enregistre le client dans le portefeuille du
  consultant connecté, avec ses dépenses pour chaque dispositif qui n'est pas exclu, puis
  relance le chiffrage (lot 3) et les alertes (lot 4) : les mesures déjà suivies sont
  chiffrées pour lui dans la foulée.
"""

from __future__ import annotations

import logging
from dataclasses import asdict
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from leypilot.api.securite import ConsultantDep, SessionDep
from leypilot.calcul.eligibilite import Eligibilite, ProfilEntreprise, fin_exercice, taille, tester
from leypilot.commun.config import reglages
from leypilot.commun.modeles.client import Client, ClientDispositif

journal = logging.getLogger(__name__)
routeur = APIRouter(prefix="/api/portefeuille", tags=["portefeuille"])

MONTANT = Field(default=None, ge=0, le=Decimal("999999999999"))


class ProfilSaisi(BaseModel):
    """Profil quantitatif de l'entreprise (tous les champs sont facultatifs : un champ
    vide rend la condition « à vérifier »)."""

    effectif: int | None = Field(default=None, ge=0, le=10_000_000)
    chiffre_affaires: Decimal | None = MONTANT
    total_bilan: Decimal | None = MONTANT
    date_creation: date | None = None
    cloture_exercice: str = Field(
        default="12-31", pattern=r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$"
    )
    regime_reel: bool | None = None
    depenses_recherche: Decimal | None = MONTANT
    depenses_innovation: Decimal | None = MONTANT
    charges_deductibles: Decimal | None = MONTANT
    capital_personnes_physiques: bool | None = None
    creation_nouvelle: bool | None = None
    dirigee_par_chercheurs: bool | None = None

    @field_validator("date_creation")
    @classmethod
    def pas_dans_le_futur(cls, valeur: date | None) -> date | None:
        if valeur is not None and valeur > date.today():
            raise ValueError("La date de création ne peut pas être dans le futur.")
        return valeur

    def profil(self) -> ProfilEntreprise:
        return ProfilEntreprise(
            **self.model_dump(include=set(ProfilEntreprise.__dataclass_fields__))
        )


class NouveauClient(ProfilSaisi):
    raison_sociale: str = Field(min_length=2, max_length=200)
    siren: str | None = Field(default=None, pattern=r"^\d{9}$")
    secteur_naf: str | None = Field(default=None, max_length=6)
    aide_jei: Decimal | None = MONTANT  # exonérations JEI de l'exercice, si le client en a

    @field_validator("raison_sociale")
    @classmethod
    def nettoyer(cls, valeur: str) -> str:
        return " ".join(valeur.split())

    @field_validator("siren", "secteur_naf", mode="before")
    @classmethod
    def vide_si_blanc(cls, valeur):
        return valeur.strip() or None if isinstance(valeur, str) else valeur


def en_json(resultat: Eligibilite) -> dict:
    donnees = asdict(resultat)
    donnees["estimation"] = None if resultat.estimation is None else float(resultat.estimation)
    return donnees


@routeur.post("/eligibilite")
def tester_eligibilite(profil: ProfilSaisi, _consultant: ConsultantDep) -> list[dict]:
    """Éligibilité au CIR, au CII et à la JEI, à la prochaine clôture. Rien n'est enregistré."""
    return [en_json(r) for r in tester(profil.profil(), date.today())]


def _rechiffrer(fabrique: sessionmaker) -> None:
    """Lots 3 et 4 après l'ajout d'un client : les mesures suivies sont chiffrées pour lui."""
    from leypilot.taches.chiffrage import executer_chiffrage
    from leypilot.taches.generer_alertes import executer_alertes

    fuseau = reglages.collecte_fuseau_horaire
    try:
        executer_chiffrage(fabrique, fuseau)
        executer_alertes(fabrique, fuseau)
    except Exception:  # le client est enregistré ; la nuit suivante rattrapera le chiffrage
        journal.exception("Chiffrage après l'ajout d'un client en échec")


def _declarations(
    client_id: int, donnees: NouveauClient, resultats: list[Eligibilite], annee: int
) -> list[ClientDispositif]:
    """Une déclaration par dispositif non exclu, avec ce que le moteur lira."""
    retenus = {r.dispositif for r in resultats if r.statut != "non_eligible"}
    lignes = []
    if "CIR" in retenus and donnees.depenses_recherche:
        lignes.append(
            ClientDispositif(
                client_id=client_id,
                dispositif="CIR",
                annee=annee,
                depenses_eligibles_eur=donnees.depenses_recherche,
            )
        )
    if "CII" in retenus and donnees.depenses_innovation:
        lignes.append(
            ClientDispositif(
                client_id=client_id,
                dispositif="CII",
                annee=annee,
                depenses_eligibles_eur=donnees.depenses_innovation,
            )
        )
    if "JEI" in retenus:
        lignes.append(
            ClientDispositif(
                client_id=client_id,
                dispositif="JEI",
                annee=annee,
                aide_declaree_eur=donnees.aide_jei,
            )
        )
    return lignes


@routeur.post("/clients", status_code=status.HTTP_201_CREATED)
def ajouter_client(
    donnees: NouveauClient,
    consultant: ConsultantDep,
    session: SessionDep,
    taches: BackgroundTasks,
) -> dict:
    """Ajoute un client au portefeuille du consultant connecté."""
    if donnees.siren and session.scalar(select(Client.id).where(Client.siren == donnees.siren)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Un client porte déjà ce numéro SIREN.")
    profil = donnees.profil()
    aujourd_hui = date.today()
    resultats = tester(profil, aujourd_hui)
    # Les clients fictifs sont chargés avec leur identifiant : la séquence PostgreSQL n'a
    # pas avancé. Le nouvel identifiant part donc du plus grand existant.
    identifiant = (session.scalar(select(func.max(Client.id))) or 0) + 1
    client = Client(
        id=identifiant,
        code=f"CLI-{identifiant:03d}",
        consultant_id=consultant.id,
        raison_sociale=donnees.raison_sociale,
        siren=donnees.siren,
        taille=taille(profil),
        effectif=donnees.effectif,
        chiffre_affaires_eur=donnees.chiffre_affaires,
        total_bilan_eur=donnees.total_bilan,
        date_creation=donnees.date_creation,
        secteur_naf=donnees.secteur_naf,
        cloture_exercice=donnees.cloture_exercice,
        charges_deductibles_eur=donnees.charges_deductibles,
        regime_reel=donnees.regime_reel,
        capital_personnes_physiques=donnees.capital_personnes_physiques,
        creation_nouvelle=donnees.creation_nouvelle,
        dirigee_par_chercheurs=donnees.dirigee_par_chercheurs,
        eligibilite={
            "teste_le": aujourd_hui.isoformat(),
            "resultats": [en_json(r) for r in resultats],
        },
    )
    session.add(client)
    session.flush()
    annee = fin_exercice(donnees.cloture_exercice, aujourd_hui).year
    session.add_all(_declarations(client.id, donnees, resultats, annee))
    session.commit()
    journal.info("Client %s ajouté par le consultant %s.", client.code, consultant.id)
    taches.add_task(
        _rechiffrer, sessionmaker(bind=session.get_bind(), autoflush=False, expire_on_commit=False)
    )
    return {"id": str(client.id), "code": client.code, "eligibilite": client.eligibilite}
