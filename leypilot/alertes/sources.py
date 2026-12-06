"""Noms de colonnes lus dans les tables des AUTRES lots — un seul endroit à ajuster.

Le lot 4 ne possède ni ``mesure`` (lot 2), ni ``impact`` / ``client`` (lot 3), ni
``journal_decision`` (lot 5) : il les lit seulement. Les noms ci-dessous sont déduits de
la répartition de la conception ; si une table réelle nomme une colonne autrement,
changer la valeur ici (la clé, côté lot 4, ne bouge pas). Mettre ``None`` pour une
colonne optionnelle qui n'existe pas : une valeur par défaut est alors utilisée.
"""

from __future__ import annotations

# --- table mesure (lot 2) : id entier -----------------------------------------------------
TABLE_MESURE = "mesure"
COLONNES_MESURE: dict[str, str | None] = {
    "id": "id",
    "dispositif": "dispositif",
    "parametre": "parametre",
    "ancienne_valeur": "ancienne_valeur",
    "nouvelle_valeur": "nouvelle_valeur",
    "statut": "statut",
    "date_entree_vigueur": "date_entree_vigueur",
}

# Champs calculés à partir d'autres colonnes ou tables du lot 2.
EXPRESSIONS_MESURE: dict[str, str] = {
    # dernier résumé produit (hors résumé provisoire en attente du LLM)
    "resume": (
        "(SELECT r.texte FROM resume r WHERE r.mesure_id = m.id AND NOT r.en_attente "
        "ORDER BY r.id DESC LIMIT 1)"
    ),
    "date_certaine": "coalesce(m.nature_date = 'certaine', false)",
    "a_verifier": "m.a_revoir",
}
_DEFAUT_MESURE = {"ancienne_valeur": "NULL", "nouvelle_valeur": "NULL"}

# --- tables impact et client (lot 3) ------------------------------------------------------
TABLE_IMPACT = "impact"
COLONNES_IMPACT: dict[str, str | None] = {
    "mesure_id": "mesure_id",
    "client_id": "client_id",
    "aide_exposee": "aide_exposee",  # euros, aide sous la loi actuelle
    "ecart": "ecart",  # euros en jeu (ex. 40 000 pour le client B)
    "statut_chiffrage": "statut_chiffrage",
    "profil_incomplet": "profil_incomplet",  # booléen posé par P3
}
# Statut posé par P3 quand le client n'est pas touché par la mesure : pas d'exposition.
STATUT_CHIFFRAGE_NON_CONCERNE = "non_concerne"

TABLE_CLIENT = "client"
COLONNES_CLIENT: dict[str, str] = {
    "id": "id",
    "consultant_id": "consultant_id",  # propriétaire du portefeuille (sert aussi à la RLS)
    "raison_sociale": "raison_sociale",
}

# --- table journal_decision (lot 5) -------------------------------------------------------
TABLE_JOURNAL = "journal_decision"
COLONNES_JOURNAL: dict[str, str] = {
    "id": "id",
    "action_id": "action_id",
    "decision": "decision",
    "reporter_au": "reporter_au",  # date de remise dans la liste si « Reporter »
    "date": "decide_le",  # horodatage de la décision (pour trouver la dernière)
}
DECISION_REPORTER = "reporter"  # valeur stockée pour « Reporter »


def _col(table_alias: str, mapping: dict, cle: str, defauts: dict | None = None) -> str:
    colonne = mapping[cle]
    if colonne is None:
        return f"{(defauts or {}).get(cle, 'NULL')} AS {cle}"
    return f"{table_alias}.{colonne} AS {cle}"


def sql_mesures() -> str:
    cols = [_col("m", COLONNES_MESURE, k, _DEFAUT_MESURE) for k in COLONNES_MESURE]
    cols += [f"{expression} AS {cle}" for cle, expression in EXPRESSIONS_MESURE.items()]
    return f"SELECT {', '.join(cols)} FROM {TABLE_MESURE} m"


def sql_expositions() -> str:
    """Une ligne par (mesure, client concerné).

    Montants chiffrés par P3 ; le portefeuille vient de ``client.consultant_id``."""
    i, c = COLONNES_IMPACT, COLONNES_CLIENT
    return f"""
        SELECT c.{c["consultant_id"]} AS consultant_id,
               i.{i["mesure_id"]}     AS mesure_id,
               c.{c["id"]}            AS client_id,
               c.{c["raison_sociale"]} AS raison_sociale,
               coalesce(i.{i["aide_exposee"]}, 0) AS aide_exposee_eur,
               -- Montant en jeu seulement pour un chiffrage « ok » : un chiffrage « à
               -- vérifier » (ancienne valeur différente de la loi) peut viser un autre
               -- paramètre (vu le 6 décembre : « le taux 43 % → 40 % » du forfait de
               -- fonctionnement, lu comme le taux du CIR, donnait un faux gain de 2,3 M€).
               CASE WHEN i.{i["statut_chiffrage"]} = 'ok' THEN i.{i["ecart"]} END AS ecart_eur,
               NOT coalesce(i.{i["profil_incomplet"]}, false) AS profil_complet
        FROM {TABLE_IMPACT} i
        JOIN {TABLE_CLIENT} c ON c.{c["id"]} = i.{i["client_id"]}
        WHERE coalesce(i.{i["statut_chiffrage"]}, '') <> '{STATUT_CHIFFRAGE_NON_CONCERNE}'
    """


def sql_actions_a_traiter() -> str:
    """Actions du consultant à afficher : jamais décidées, ou dont la DERNIÈRE décision est
    « Reporter » avec une date de report échue. Accepter / Rejeter les retire de la liste."""
    j = COLONNES_JOURNAL
    return f"""
        SELECT a.id, a.alerte_id, a.client_id, a.action_type, a.texte, a.score_priorite,
               a.echeance, d.decision AS derniere_decision, d.reporter_au
        FROM action a
        LEFT JOIN LATERAL (
            SELECT jd.{j["decision"]} AS decision, jd.{j["reporter_au"]} AS reporter_au
            FROM {TABLE_JOURNAL} jd
            WHERE jd.{j["action_id"]} = a.id
            ORDER BY jd.{j["date"]} DESC, jd.{j["id"]} DESC
            LIMIT 1
        ) d ON true
        WHERE a.consultant_id = :cid
          AND (d.decision IS NULL
               OR (d.decision = '{DECISION_REPORTER}' AND d.reporter_au <= :aujourd_hui))
        ORDER BY a.score_priorite DESC, a.echeance NULLS LAST, a.id
    """
