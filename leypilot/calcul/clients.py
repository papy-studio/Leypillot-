"""Profil client pour le moteur (lot 3, S4) : clients fictifs et entrées du calcul."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from leypilot.commun.modeles.client import Client, ClientDispositif

CLIENTS_FICTIFS = Path(__file__).parents[2] / "donnees_exemple" / "lot3_clients_fictifs.json"


def _decimal(valeur) -> Decimal | None:
    return None if valeur is None else Decimal(str(valeur))


def charger_clients_fictifs(session: Session, fichier: Path = CLIENTS_FICTIFS) -> list[Client]:
    """Écrit les clients fictifs en base. Un client déjà présent (même code) est ignoré."""
    donnees = json.loads(fichier.read_text(encoding="utf-8"))
    clients = []
    for ligne in donnees["clients"]:
        client = session.scalar(select(Client).where(Client.code == ligne["code"]))
        if client is None:
            client = Client(
                id=ligne["id"],
                code=ligne["code"],
                consultant_id=ligne["consultant_id"],
                raison_sociale=ligne["raison_sociale"],
                siren=ligne.get("siren"),
                taille=ligne.get("taille"),
                effectif=ligne.get("effectif"),
                chiffre_affaires_eur=_decimal(ligne.get("chiffre_affaires_eur")),
                total_bilan_eur=_decimal(ligne.get("total_bilan_eur")),
                date_creation=(
                    date.fromisoformat(ligne["date_creation"])
                    if ligne.get("date_creation")
                    else None
                ),
                secteur_naf=ligne.get("secteur_naf"),
                cloture_exercice=ligne.get("cloture_exercice", "12-31"),
            )
            session.add(client)
            for declaration in ligne.get("dispositifs", []):
                session.add(
                    ClientDispositif(
                        client_id=ligne["id"],
                        dispositif=declaration["dispositif"],
                        annee=declaration["annee"],
                        depenses_eligibles_eur=_decimal(declaration.get("depenses_eligibles_eur")),
                        taux_applique=_decimal(declaration.get("taux_applique")),
                        aide_declaree_eur=_decimal(declaration.get("aide_declaree_eur")),
                    )
                )
        clients.append(client)
    session.flush()
    return clients


def entrees_client(session: Session, client: Client, dispositif: str) -> dict:
    """Les entrées du moteur pour ce client et ce dispositif.

    Hypothèse à faire confirmer par Leyton : on reprend les dépenses de la dernière
    année déclarée pour l'exercice chiffré.
    """
    declaration = session.scalar(
        select(ClientDispositif)
        .where(ClientDispositif.client_id == client.id, ClientDispositif.dispositif == dispositif)
        .order_by(ClientDispositif.annee.desc())
    )
    depenses = declaration.depenses_eligibles_eur if declaration is not None else None
    entrees: dict = {
        "effectif": client.effectif,
        "chiffre_affaires": client.chiffre_affaires_eur,
        "total_bilan": client.total_bilan_eur,
        "date_creation": client.date_creation,
    }
    if dispositif == "CII":
        entrees["depenses_innovation"] = depenses
    elif dispositif == "CIR":
        entrees["depenses_recherche"] = depenses
    elif dispositif == "JEI":
        entrees["aide_declaree"] = (
            declaration.aide_declaree_eur if declaration is not None else None
        )
        # Pas encore dans le profil client : nécessaire seulement si une mesure porte sur
        # la part minimale des dépenses de recherche (le moteur le signale alors).
        entrees["part_depenses_recherche"] = None
    return entrees


def clients_concernes(session: Session, dispositif: str) -> list[Client]:
    """Les clients qui ont déjà déclaré ce dispositif (ceux qu'une mesure peut toucher)."""
    return list(
        session.scalars(
            select(Client)
            .join(ClientDispositif, ClientDispositif.client_id == Client.id)
            .where(ClientDispositif.dispositif == dispositif)
            .distinct()
            .order_by(Client.id)
        )
    )
