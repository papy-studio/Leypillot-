"""Accès base PostgreSQL du lot 4 (SQLAlchemy Core, requêtes SQL explicites).

Toutes les fonctions prennent une connexion SQLAlchemy ouverte (``engine.begin()``).
- côté tâche planifiée : rôle ``leypilot_batch`` (BYPASSRLS) ;
- côté API : rôle ``leypilot_app`` + ``ouvrir_contexte_consultant()`` en début
  de transaction, pour que la RLS filtre le portefeuille.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from typing import Any, Iterable, Optional

from sqlalchemy import text

from .generateur import EtatAlerteExistante
from .modeles import (
    AlerteCalculee,
    AvisAlerte,
    ExpositionClient,
    MesureEntrante,
    ParametresConsultant,
    ParametresConsultantMaj,
)

_CHAMPS_PARAMS = list(ParametresConsultantMaj.model_fields)


def _json(obj: Any) -> str:
    return json.dumps(obj, default=lambda o: str(o) if isinstance(o, (Decimal, date)) else o,
                      ensure_ascii=False)


# --------------------------------------------------------------------- contexte RLS
def ouvrir_contexte_consultant(conn, consultant_id: int, role: str = "consultant") -> None:
    """À appeler en début de transaction côté API (SET LOCAL = durée de la transaction)."""
    conn.execute(text("SELECT set_config('app.consultant_id', :cid, true), set_config('app.role', :role, true)"),
                 {"cid": str(int(consultant_id)), "role": role})


# --------------------------------------------------------------------- lectures
def lire_expositions(conn) -> list[ExpositionClient]:
    rows = conn.execute(text("""
        SELECT consultant_id, client_id, client_code, raison_sociale, dispositif,
               coalesce(aide_exposee_eur, 0) AS aide_exposee_eur, profil_complet
        FROM v_exposition_client
    """)).mappings()
    return [ExpositionClient(**r) for r in rows]


def lire_parametres(conn) -> dict[int, ParametresConsultant]:
    """Paramètres de TOUS les consultants ; valeurs par défaut si aucune ligne."""
    rows = conn.execute(text("""
        SELECT u.id AS consultant_id, p.seuil_score, p.seuil_urgence_eur, p.delai_urgence_jours,
               p.montant_reference_eur, p.max_alertes_par_jour, p.dispositifs_suivis,
               p.inclure_sans_client, p.relance_heures, p.nb_relances_max,
               (p.consultant_id IS NOT NULL) AS a_des_parametres
        FROM utilisateur u
        LEFT JOIN parametres_consultant p ON p.consultant_id = u.id
        WHERE u.role = 'consultant'
    """)).mappings()
    resultat = {}
    for r in rows:
        r = dict(r)
        if r.pop("a_des_parametres"):
            resultat[r["consultant_id"]] = ParametresConsultant(**r)
        else:
            resultat[r["consultant_id"]] = ParametresConsultant(consultant_id=r["consultant_id"])
    return resultat


def lire_parametres_consultant(conn, consultant_id: int) -> ParametresConsultant:
    r = conn.execute(text("""
        SELECT consultant_id, seuil_score, seuil_urgence_eur, delai_urgence_jours,
               montant_reference_eur, max_alertes_par_jour, dispositifs_suivis,
               inclure_sans_client, relance_heures, nb_relances_max
        FROM parametres_consultant WHERE consultant_id = :cid
    """), {"cid": consultant_id}).mappings().first()
    return ParametresConsultant(**r) if r else ParametresConsultant(consultant_id=consultant_id)


def lire_alertes_existantes(conn, phase: str = "changement") -> dict[tuple[int, str], EtatAlerteExistante]:
    rows = conn.execute(text("""
        SELECT consultant_id, mesure_id, statut_mesure,
               coalesce(detail_score->>'empreinte_etape', '') AS empreinte_etape
        FROM alerte WHERE phase = :phase
    """), {"phase": phase}).mappings()
    return {(r["consultant_id"], r["mesure_id"]): EtatAlerteExistante(r["statut_mesure"], r["empreinte_etape"])
            for r in rows}


def compter_nouvelles_du_jour(conn, jour: date) -> dict[int, int]:
    rows = conn.execute(text("""
        SELECT consultant_id, count(*) AS n FROM alerte
        WHERE cree_le::date = :jour AND niveau = 'information'
        GROUP BY consultant_id
    """), {"jour": jour}).mappings()
    return {r["consultant_id"]: r["n"] for r in rows}


# --------------------------------------------------------------------- écritures
def synchroniser_mesures(conn, mesures: Iterable[MesureEntrante]) -> int:
    """MVP : recopie les mesures du JSON de P2 dans la table ``mesure``.
    À retirer quand P2 écrit directement sa table."""
    n = 0
    for m in mesures:
        conn.execute(text("""
            INSERT INTO mesure (id, dispositif, parametre, ancienne_valeur, nouvelle_valeur, statut,
                                date_entree_vigueur, date_certaine, resume, a_verifier)
            VALUES (:id, :dispositif, :parametre, :ancienne_valeur, :nouvelle_valeur, :statut,
                    :date_entree_vigueur, :date_certaine, :resume, :a_verifier)
            ON CONFLICT (id) DO UPDATE SET
                statut = EXCLUDED.statut, ancienne_valeur = EXCLUDED.ancienne_valeur,
                nouvelle_valeur = EXCLUDED.nouvelle_valeur,
                date_entree_vigueur = EXCLUDED.date_entree_vigueur,
                date_certaine = EXCLUDED.date_certaine, resume = EXCLUDED.resume,
                a_verifier = EXCLUDED.a_verifier, mis_a_jour_le = now()
        """), {**m.model_dump(),
               "ancienne_valeur": None if m.ancienne_valeur is None else str(m.ancienne_valeur),
               "nouvelle_valeur": None if m.nouvelle_valeur is None else str(m.nouvelle_valeur)})
        n += 1
    return n


def enregistrer_alertes(conn, alertes: Iterable[AlerteCalculee]) -> list[int]:
    """Upsert par (consultant, mesure, phase) : version + 1 et remise à zéro des
    relances à chaque nouvelle étape. Retourne les ids (pour les notifications P5)."""
    ids = []
    for a in alertes:
        r = conn.execute(text("""
            INSERT INTO alerte (consultant_id, mesure_id, phase, niveau, score, statut_mesure,
                                aide_exposee_eur, nb_clients, clients_concernes, jours_restants,
                                titre, resume, detail_score)
            VALUES (:consultant_id, :mesure_id, :phase, :niveau, :score, :statut_mesure,
                    :aide_exposee_eur, :nb_clients, CAST(:clients_concernes AS JSONB), :jours_restants,
                    :titre, :resume, CAST(:detail_score AS JSONB))
            ON CONFLICT ON CONSTRAINT uq_alerte_regroupement DO UPDATE SET
                niveau = EXCLUDED.niveau, score = EXCLUDED.score,
                statut_mesure = EXCLUDED.statut_mesure,
                aide_exposee_eur = EXCLUDED.aide_exposee_eur, nb_clients = EXCLUDED.nb_clients,
                clients_concernes = EXCLUDED.clients_concernes,
                jours_restants = EXCLUDED.jours_restants, titre = EXCLUDED.titre,
                resume = EXCLUDED.resume, detail_score = EXCLUDED.detail_score,
                version = alerte.version + 1, nb_relances = 0, derniere_relance_le = NULL,
                mis_a_jour_le = now()
            RETURNING id
        """), {
            "consultant_id": a.consultant_id, "mesure_id": a.mesure_id, "phase": a.phase,
            "niveau": a.niveau, "score": a.score, "statut_mesure": a.statut_mesure,
            "aide_exposee_eur": a.aide_exposee_eur, "nb_clients": a.nb_clients,
            "clients_concernes": _json([c.model_dump() for c in a.clients_concernes]),
            "jours_restants": a.jours_restants, "titre": a.titre, "resume": a.resume,
            "detail_score": _json(a.detail_score),
        }).first()
        ids.append(r[0])
    return ids


def marquer_relancees(conn, ids: list[int]) -> None:
    if ids:
        conn.execute(text("""
            UPDATE alerte SET nb_relances = nb_relances + 1, derniere_relance_le = now()
            WHERE id = ANY(:ids)
        """), {"ids": ids})


# --------------------------------------------------------------------- côté consultant (API)
def maj_parametres_consultant(conn, consultant_id: int, maj: ParametresConsultantMaj) -> ParametresConsultant:
    valeurs = maj.model_dump(exclude_unset=True)
    actuels = lire_parametres_consultant(conn, consultant_id).model_dump()
    actuels.update(valeurs)
    p = ParametresConsultant(**actuels)  # revalide l'ensemble
    cols = ", ".join(_CHAMPS_PARAMS)
    vals = ", ".join(f":{c}" for c in _CHAMPS_PARAMS)
    sets = ", ".join(f"{c} = EXCLUDED.{c}" for c in _CHAMPS_PARAMS)
    conn.execute(text(f"""
        INSERT INTO parametres_consultant (consultant_id, {cols}) VALUES (:consultant_id, {vals})
        ON CONFLICT (consultant_id) DO UPDATE SET {sets}
    """), p.model_dump())
    return p


def lister_alertes(conn, consultant_id: int, non_lues_seulement: bool = False,
                   limite: int = 50) -> list[dict]:
    rows = conn.execute(text("""
        SELECT a.id, a.mesure_id, a.phase, a.niveau, a.score, a.statut_mesure, a.titre, a.resume,
               a.aide_exposee_eur, a.nb_clients, a.clients_concernes, a.jours_restants,
               a.version, a.mis_a_jour_le,
               (l.version_lue IS NOT NULL AND l.version_lue >= a.version) AS lue
        FROM alerte a
        LEFT JOIN lecture_alerte l ON l.alerte_id = a.id AND l.consultant_id = :cid
        WHERE a.consultant_id = :cid
          AND (NOT :non_lues OR l.version_lue IS NULL OR l.version_lue < a.version)
        ORDER BY (a.niveau = 'urgent') DESC, a.mis_a_jour_le DESC
        LIMIT :limite
    """), {"cid": consultant_id, "non_lues": non_lues_seulement, "limite": limite}).mappings()
    return [dict(r) for r in rows]


def detail_alerte(conn, alerte_id: int) -> Optional[dict]:
    r = conn.execute(text("SELECT * FROM alerte WHERE id = :id"), {"id": alerte_id}).mappings().first()
    return dict(r) if r else None


def marquer_lue(conn, alerte_id: int, consultant_id: int) -> bool:
    r = conn.execute(text("""
        INSERT INTO lecture_alerte (alerte_id, consultant_id, version_lue)
        SELECT id, :cid, version FROM alerte WHERE id = :id
        ON CONFLICT (alerte_id, consultant_id) DO UPDATE
            SET version_lue = EXCLUDED.version_lue, lu_le = now()
        RETURNING alerte_id
    """), {"id": alerte_id, "cid": consultant_id}).first()
    return r is not None


def donner_avis(conn, alerte_id: int, consultant_id: int, avis: AvisAlerte) -> None:
    conn.execute(text("""
        INSERT INTO avis_alerte (alerte_id, consultant_id, utile, motif, commentaire)
        VALUES (:id, :cid, :utile, :motif, :commentaire)
        ON CONFLICT (alerte_id, consultant_id) DO UPDATE
            SET utile = EXCLUDED.utile, motif = EXCLUDED.motif,
                commentaire = EXCLUDED.commentaire, donne_le = now()
    """), {"id": alerte_id, "cid": consultant_id, **avis.model_dump()})


def part_utiles_consultant(conn, consultant_id: int) -> Optional[float]:
    r = conn.execute(text("""
        SELECT avg(utile::int)::float AS part FROM avis_alerte WHERE consultant_id = :cid
    """), {"cid": consultant_id}).first()
    return None if r is None or r[0] is None else round(r[0], 4)
