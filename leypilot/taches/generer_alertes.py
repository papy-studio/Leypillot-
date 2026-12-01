"""Tâche planifiée du lot 4 : mesures de P2 -> alertes de phase 1.

Déclencheur : après la collecte nocturne et le traitement de P2 (horaire tenu
par P5 dans le planificateur), ou à la demande.

Deux modes :

1. Avec la base (normal) — variable LEYPILOT_DATABASE_URL, rôle leypilot_batch :
       python -m leypilot.taches.generer_alertes generer --mesures donnees_exemple/mesures_exemple.json \
              --synchroniser-mesures
       python -m leypilot.taches.generer_alertes relancer

2. Sans base (démo / tests) — tout vient des fichiers JSON :
       python -m leypilot.taches.generer_alertes generer --sans-base \
              --mesures donnees_exemple/mesures_exemple.json \
              --clients donnees_exemple/clients_fictifs.json --date 2026-11-28
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Optional

from leypilot.alertes.generateur import ResultatGeneration, generer_alertes
from leypilot.alertes.modeles import ExpositionClient, MesureEntrante, ParametresConsultant

log = logging.getLogger("leypilot.alertes")


# --------------------------------------------------------------------- lecture des fichiers
def charger_mesures(chemin: Path) -> list[MesureEntrante]:
    """Accepte ``{"mesures": [...]}`` (contrat v1) ou une liste brute."""
    data = json.loads(Path(chemin).read_text(encoding="utf-8"))
    brutes = data["mesures"] if isinstance(data, dict) else data
    mesures, erreurs = [], 0
    for b in brutes:
        try:
            mesures.append(MesureEntrante.model_validate(b))
        except Exception as e:  # une mesure invalide ne bloque pas les autres
            erreurs += 1
            log.warning("mesure ignorée (%s) : %s", b.get("id", "?"), e)
    if erreurs:
        log.warning("%d mesure(s) invalide(s) ignorée(s)", erreurs)
    return mesures


def expositions_depuis_json(chemin: Path) -> tuple[list[ExpositionClient], list[int]]:
    """Reproduit la vue v_exposition_client à partir de clients_fictifs.json."""
    data = json.loads(Path(chemin).read_text(encoding="utf-8"))
    consultants = [u["id"] for u in data["utilisateurs"] if u["role"] == "consultant"]
    expos = []
    for c in data["clients"]:
        complet = all(c.get(k) is not None for k in ("taille", "effectif", "chiffre_affaires_eur", "date_creation"))
        derniere: dict[str, dict] = {}
        for d in c["dispositifs"]:
            if d["dispositif"] not in derniere or d["annee"] > derniere[d["dispositif"]]["annee"]:
                derniere[d["dispositif"]] = d
        for d in derniere.values():
            expos.append(ExpositionClient(
                consultant_id=c["consultant_id"], client_id=c["id"], client_code=c["code"],
                raison_sociale=c["raison_sociale"], dispositif=d["dispositif"],
                aide_exposee_eur=Decimal(str(d["aide_declaree_eur"] or 0)), profil_complet=complet,
            ))
    return expos, consultants


def _vers_json(res: ResultatGeneration) -> str:
    return json.dumps(
        {"alertes": [a.model_dump(mode="json") for a in res.alertes], "ecartees": res.ecartees},
        ensure_ascii=False, indent=2,
    )


def _notifier(ids: list[int]) -> None:
    """Passe la main à P5 (Web Push). Pas d'e-mail : principe du projet."""
    try:
        from leypilot.api.notifications import envoyer_push_alertes  # fourni par P5
    except ImportError:
        log.info("notifications P5 non disponibles : %d alerte(s) à pousser %s", len(ids), ids)
        return
    envoyer_push_alertes(ids)


# --------------------------------------------------------------------- commandes
def cmd_generer(a: argparse.Namespace) -> int:
    aujourd_hui = date.fromisoformat(a.date) if a.date else date.today()
    mesures = charger_mesures(a.mesures)

    if a.sans_base:
        if not a.clients:
            log.error("--clients est obligatoire avec --sans-base")
            return 2
        expos, consultants = expositions_depuis_json(a.clients)
        parametres = {cid: ParametresConsultant(consultant_id=cid) for cid in consultants}
        if a.parametres:
            for p in json.loads(Path(a.parametres).read_text(encoding="utf-8")):
                parametres[p["consultant_id"]] = ParametresConsultant.model_validate(p)
        res = generer_alertes(mesures, expos, parametres, aujourd_hui)
        sortie = _vers_json(res)
        if a.sortie:
            Path(a.sortie).write_text(sortie, encoding="utf-8")
        else:
            print(sortie)
        log.info("%d alerte(s), %d écartée(s)", len(res.alertes), len(res.ecartees))
        return 0

    from sqlalchemy import create_engine

    from leypilot.alertes import depot

    engine = create_engine(_url_base())
    with engine.begin() as conn:
        if a.synchroniser_mesures:
            depot.synchroniser_mesures(conn, mesures)
        res = generer_alertes(
            mesures,
            depot.lire_expositions(conn),
            depot.lire_parametres(conn),
            aujourd_hui,
            alertes_existantes=depot.lire_alertes_existantes(conn),
            nouvelles_deja_creees_aujourdhui=depot.compter_nouvelles_du_jour(conn, aujourd_hui),
        )
        ids = depot.enregistrer_alertes(conn, res.alertes)
    log.info("%d alerte(s) enregistrée(s), %d écartée(s)", len(ids), len(res.ecartees))
    for e in res.ecartees:
        log.debug("écartée : %s", e)
    _notifier(ids)
    return 0


def cmd_relancer(a: argparse.Namespace) -> int:
    from sqlalchemy import create_engine, text

    from leypilot.alertes import depot
    from leypilot.alertes.suivi import AlerteSuivie, alertes_a_relancer

    engine = create_engine(_url_base())
    with engine.begin() as conn:
        rows = conn.execute(text("""
            SELECT id, consultant_id, niveau, version, mis_a_jour_le, nb_relances, derniere_relance_le
            FROM alerte WHERE niveau = 'urgent'
        """)).mappings()
        alertes = [AlerteSuivie(**r) for r in rows]
        lues = {r[0]: r[1] for r in conn.execute(text("SELECT alerte_id, max(version_lue) FROM lecture_alerte GROUP BY alerte_id"))}
        ids = alertes_a_relancer(alertes, lues, depot.lire_parametres(conn), datetime.now(timezone.utc))
        depot.marquer_relancees(conn, ids)
    log.info("%d alerte(s) urgente(s) relancée(s)", len(ids))
    _notifier(ids)
    return 0


def _url_base() -> str:
    url = os.environ.get("LEYPILOT_DATABASE_URL")
    if not url:
        raise SystemExit("LEYPILOT_DATABASE_URL non défini (ex. postgresql+psycopg://leypilot_batch@localhost/leypilot)")
    return url


def main(argv: Optional[list[str]] = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s",
                        stream=sys.stderr)
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="commande", required=True)

    g = sub.add_parser("generer", help="mesures -> alertes de phase 1")
    g.add_argument("--mesures", type=Path, required=True, help="JSON produit par P2")
    g.add_argument("--date", help="date de référence AAAA-MM-JJ (défaut : aujourd'hui)")
    g.add_argument("--synchroniser-mesures", action="store_true",
                   help="MVP : recopier le JSON dans la table mesure")
    g.add_argument("--sans-base", action="store_true", help="démo sans PostgreSQL")
    g.add_argument("--clients", type=Path, help="clients_fictifs.json (mode --sans-base)")
    g.add_argument("--parametres", type=Path, help="liste JSON de paramètres consultant (mode --sans-base)")
    g.add_argument("--sortie", type=Path, help="fichier JSON de sortie (mode --sans-base)")
    g.set_defaults(func=cmd_generer)

    r = sub.add_parser("relancer", help="relance des alertes urgentes non lues")
    r.set_defaults(func=cmd_relancer)

    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
