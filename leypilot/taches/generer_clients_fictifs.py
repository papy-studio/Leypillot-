"""Génère le jeu de clients fictifs du MVP (déterministe, graine fixe).

Sorties (par défaut dans ``donnees_exemple/``) :
  * ``clients_fictifs.sql``  : INSERT à charger après ``01_schema_lot4.sql`` ;
  * ``clients_fictifs.json`` : même contenu, pour la tâche d'alertes en mode ``--sans-base``.

Le client B du fil rouge est toujours présent (consultant 1) :
  CII, 400 000 € de dépenses, taux 30 % -> aide déclarée 120 000 €.
  Si le taux passe à 20 %, 40 000 € sont en jeu (chiffré par P3, phase 2).

Usage :
    python -m leypilot.taches.generer_clients_fictifs --clients 24 --consultants 3 --graine 42
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

ANNEE_DECLAREE = 2025
TAUX_ACTUELS = {"CIR": 0.30, "CII": 0.30}     # taux « loi actuelle » du fil rouge
PLAFOND_CII_DEPENSES = 400_000
NAF = ["62.01Z", "72.19Z", "28.99B", "26.11Z", "21.20Z", "71.12B", "58.29C", "27.90Z"]
NOMS = ["Alto", "Bastide", "Céleste", "Dunes", "Écume", "Fjord", "Granit", "Halo", "Iris", "Jade",
        "Krypton", "Lagune", "Mistral", "Nacre", "Opale", "Pampa", "Quartz", "Rivage", "Sirocco",
        "Toundra", "Ubac", "Vallon", "Wapiti", "Xénon", "Yole", "Zénith"]
FORMES = ["SAS", "SA", "SARL"]


@dataclass
class Utilisateur:
    id: int
    email: str
    nom: str
    role: str


@dataclass
class LigneDispositif:
    dispositif: str
    annee: int
    depenses_eligibles_eur: Optional[float]
    taux_applique: Optional[float]
    aide_declaree_eur: float


@dataclass
class Client:
    id: int
    code: str
    consultant_id: int
    raison_sociale: str
    siren: str
    taille: Optional[str]
    effectif: Optional[int]
    chiffre_affaires_eur: Optional[float]
    total_bilan_eur: Optional[float]
    date_creation: Optional[str]
    secteur_naf: str
    cloture_exercice: str = "12-31"
    dispositifs: list[LigneDispositif] = field(default_factory=list)


def siren_luhn(rng: random.Random) -> str:
    """SIREN fictif à 9 chiffres valide selon Luhn (préfixe 9 = jamais attribué en pratique)."""
    while True:
        corps = "9" + "".join(str(rng.randint(0, 9)) for _ in range(8))
        total = 0
        for i, c in enumerate(corps):
            n = int(c)
            if i % 2 == 1:
                n *= 2
                n = n - 9 if n > 9 else n
            total += n
        if total % 10 == 0:
            return corps


def taille_ue(effectif: int, ca: float, bilan: float) -> str:
    if effectif < 10 and (ca <= 2e6 or bilan <= 2e6):
        return "TPE"
    if effectif < 250 and (ca <= 50e6 or bilan <= 43e6):
        return "PME"
    if effectif < 5000 and (ca <= 1.5e9 or bilan <= 2e9):
        return "ETI"
    return "GE"


def client_b(consultant_id: int) -> Client:
    return Client(
        id=1, code="CLI-B", consultant_id=consultant_id,
        raison_sociale="Client B — Atelier Boréal SAS", siren="900000016",
        taille="PME", effectif=48, chiffre_affaires_eur=7_800_000.0, total_bilan_eur=5_200_000.0,
        date_creation="2016-03-14", secteur_naf="28.99B",
        dispositifs=[LigneDispositif("CII", ANNEE_DECLAREE, 400_000.0, 0.30, 120_000.0)],
    )


def generer(nb_clients: int, nb_consultants: int, graine: int) -> tuple[list[Utilisateur], list[Client]]:
    rng = random.Random(graine)
    utilisateurs = [Utilisateur(i, f"consultant{i}@leypilot.test", f"Consultant {i}", "consultant")
                    for i in range(1, nb_consultants + 1)]
    utilisateurs.append(Utilisateur(nb_consultants + 1, "expert@leypilot.test", "Expert fiscal", "expert"))

    clients = [client_b(1)]
    sirens = {clients[0].siren}
    for i in range(2, nb_clients + 1):
        consultant_id = (i - 1) % nb_consultants + 1
        effectif = int(rng.choice([rng.randint(3, 9), rng.randint(10, 249), rng.randint(250, 2000)]))
        ca = round(effectif * rng.uniform(80_000, 220_000), -3)
        bilan = round(ca * rng.uniform(0.4, 1.1), -3)
        age = rng.randint(1, 25)
        creation = date(ANNEE_DECLAREE - age, rng.randint(1, 12), rng.randint(1, 28))
        siren = siren_luhn(rng)
        while siren in sirens:
            siren = siren_luhn(rng)
        sirens.add(siren)

        lignes: list[LigneDispositif] = []
        if rng.random() < 0.7:
            dep = round(rng.uniform(80_000, 3_000_000), -3)
            lignes.append(LigneDispositif("CIR", ANNEE_DECLAREE, dep, TAUX_ACTUELS["CIR"],
                                          round(dep * TAUX_ACTUELS["CIR"], 2)))
        t = taille_ue(effectif, ca, bilan)
        if t in ("TPE", "PME") and rng.random() < 0.5:
            dep = round(rng.uniform(30_000, PLAFOND_CII_DEPENSES), -3)
            lignes.append(LigneDispositif("CII", ANNEE_DECLAREE, dep, TAUX_ACTUELS["CII"],
                                          round(dep * TAUX_ACTUELS["CII"], 2)))
        if age < 8 and t in ("TPE", "PME") and rng.random() < 0.6:
            # JEI : exonération de charges sociales déclarée (pas de « taux »)
            lignes.append(LigneDispositif("JEI", ANNEE_DECLAREE, None, None,
                                          round(rng.uniform(15_000, 180_000), 2)))
        if not lignes:
            dep = round(rng.uniform(80_000, 600_000), -3)
            lignes.append(LigneDispositif("CIR", ANNEE_DECLAREE, dep, TAUX_ACTUELS["CIR"],
                                          round(dep * TAUX_ACTUELS["CIR"], 2)))

        incomplet = rng.random() < 0.12  # quelques profils incomplets, pour le cas « profil incomplet »
        clients.append(Client(
            id=i, code=f"CLI-{i:03d}", consultant_id=consultant_id,
            raison_sociale=f"{rng.choice(NOMS)} {rng.choice(['Tech', 'Industrie', 'Labs', 'Systèmes', 'Bio'])} {rng.choice(FORMES)}",
            siren=siren, taille=None if incomplet else t, effectif=effectif,
            chiffre_affaires_eur=ca, total_bilan_eur=bilan,
            date_creation=None if incomplet else creation.isoformat(),
            secteur_naf=rng.choice(NAF),
            cloture_exercice=rng.choice(["12-31", "12-31", "12-31", "06-30", "03-31"]),
            dispositifs=lignes,
        ))
    return utilisateurs, clients


def _sql(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, (int, float)):
        return repr(v)
    return "'" + str(v).replace("'", "''") + "'"


def vers_sql(utilisateurs: list[Utilisateur], clients: list[Client]) -> str:
    out = ["-- Généré par leypilot/taches/generer_clients_fictifs.py — ne pas modifier à la main.",
           "-- Charger après 01_schema_lot4.sql (et avant 02_rls_lot4.sql ou en tant que propriétaire).",
           "BEGIN;", ""]
    for u in utilisateurs:
        out.append(f"INSERT INTO utilisateur (id, email, nom, role) VALUES "
                   f"({u.id}, {_sql(u.email)}, {_sql(u.nom)}, {_sql(u.role)}) ON CONFLICT (id) DO NOTHING;")
    out.append("")
    for c in clients:
        out.append(
            "INSERT INTO client (id, code, consultant_id, raison_sociale, siren, taille, effectif, "
            "chiffre_affaires_eur, total_bilan_eur, date_creation, secteur_naf, cloture_exercice) VALUES ("
            + ", ".join(_sql(x) for x in (c.id, c.code, c.consultant_id, c.raison_sociale, c.siren, c.taille,
                                          c.effectif, c.chiffre_affaires_eur, c.total_bilan_eur,
                                          c.date_creation, c.secteur_naf, c.cloture_exercice))
            + ") ON CONFLICT (id) DO NOTHING;")
        for d in c.dispositifs:
            out.append(
                "INSERT INTO client_dispositif (client_id, dispositif, annee, depenses_eligibles_eur, "
                "taux_applique, aide_declaree_eur) VALUES ("
                + ", ".join(_sql(x) for x in (c.id, d.dispositif, d.annee, d.depenses_eligibles_eur,
                                              d.taux_applique, d.aide_declaree_eur))
                + ") ON CONFLICT DO NOTHING;")
    out += ["",
            "SELECT setval(pg_get_serial_sequence('utilisateur', 'id'), (SELECT max(id) FROM utilisateur));",
            "SELECT setval(pg_get_serial_sequence('client', 'id'), (SELECT max(id) FROM client));",
            "",
            "-- Paramètres explicites pour le consultant 1 (les autres gardent les valeurs par défaut)",
            "INSERT INTO parametres_consultant (consultant_id, seuil_score, seuil_urgence_eur) "
            "VALUES (1, 40, 50000) ON CONFLICT (consultant_id) DO NOTHING;",
            "", "COMMIT;", ""]
    return "\n".join(out)


def vers_json(utilisateurs: list[Utilisateur], clients: list[Client]) -> str:
    return json.dumps({"utilisateurs": [asdict(u) for u in utilisateurs],
                       "clients": [asdict(c) for c in clients]},
                      ensure_ascii=False, indent=2)


def main(argv: Optional[list[str]] = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--clients", type=int, default=24)
    p.add_argument("--consultants", type=int, default=3)
    p.add_argument("--graine", type=int, default=42)
    p.add_argument("--dossier", type=Path, default=Path("donnees_exemple"))
    a = p.parse_args(argv)

    utilisateurs, clients = generer(a.clients, a.consultants, a.graine)
    a.dossier.mkdir(parents=True, exist_ok=True)
    (a.dossier / "clients_fictifs.sql").write_text(vers_sql(utilisateurs, clients), encoding="utf-8")
    (a.dossier / "clients_fictifs.json").write_text(vers_json(utilisateurs, clients), encoding="utf-8")
    print(f"{len(clients)} clients, {a.consultants} consultants -> {a.dossier}/clients_fictifs.(sql|json)")


if __name__ == "__main__":
    main()
