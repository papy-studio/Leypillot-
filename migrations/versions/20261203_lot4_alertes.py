"""lot 4 : alertes, paramètres consultant, actions + RLS (sans rôle expert)

Crée UNIQUEMENT les tables du lot 4. Les tables utilisateur (lot 5), client (lot 3),
mesure (lot 2, id entier) et impact (lot 3) existent déjà : elles ne sont ni créées
ni modifiées, hormis l'activation de la RLS sur client et impact (politiques par
consultant, confiées au lot 4 dans la répartition).

A REMPLIR AVANT DE LANCER (voir ``alembic heads``) :
  * ``down_revision`` : la révision la plus récente de la branche principale ;
  * ``depends_on``    : les révisions qui créent utilisateur, mesure, client et impact
                        (lots 2, 3 et 5), pour que cette migration passe après elles.

Hypothèses sur les autres lots, à vérifier :
  * utilisateur.id, client.id et mesure.id sont des entiers ;
  * client.consultant_id désigne le consultant propriétaire du portefeuille ;
  * impact.client_id référence client.id.

Les instructions sont passées avec ``op.execute`` (SQL explicite) pour que le DDL, les
triggers et la RLS vivent au même endroit. Les colonnes doivent rester identiques à
``leypilot/commun/modeles/alertes.py``.
"""

from alembic import op

revision = "20261203_lot4_alertes"
down_revision = None            # A REMPLACER (tête actuelle de l'historique)
branch_labels = None
depends_on = None               # A REMPLACER, ex. ("<rev_lot2>", "<rev_lot3>", "<rev_lot5>")

# Statuts de mesure pour lesquels une action est autorisée (contrainte A5).
# A aligner sur la machine à états définitive de P2.
STATUTS_VOTES = ("votee_definitivement", "promulguee", "publiee_jo", "en_vigueur")


def upgrade() -> None:
    _roles()
    _tables()
    _triggers()
    _rls()
    _catalogue_actions()


def downgrade() -> None:
    for sql in (
        # RLS : politiques du lot 4, puis retrait de la RLS posée sur client et impact
        "DROP POLICY IF EXISTS p_client_portefeuille ON client",
        "ALTER TABLE client DISABLE ROW LEVEL SECURITY",
        """DO $$ BEGIN
               IF to_regclass('public.impact') IS NOT NULL THEN
                   EXECUTE 'DROP POLICY IF EXISTS p_impact_portefeuille ON impact';
                   EXECUTE 'ALTER TABLE impact DISABLE ROW LEVEL SECURITY';
               END IF;
           END $$""",
        "DROP TABLE IF EXISTS action",
        "DROP TABLE IF EXISTS action_type",
        "DROP TABLE IF EXISTS avis_alerte",
        "DROP TABLE IF EXISTS lecture_alerte",
        "DROP TABLE IF EXISTS alerte",
        "DROP TABLE IF EXISTS parametres_consultant",
        "DROP FUNCTION IF EXISTS f_action_mesure_votee()",
        "DROP FUNCTION IF EXISTS f_touch_mis_a_jour()",
        "DROP FUNCTION IF EXISTS app_consultant_id()",
        # Les rôles leypilot_app / leypilot_batch ne sont pas supprimés (partagés avec P5).
    ):
        op.execute(sql)


# ---------------------------------------------------------------------------
def _roles() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leypilot_app') THEN
                CREATE ROLE leypilot_app LOGIN;     -- API : soumis à la RLS
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leypilot_batch') THEN
                CREATE ROLE leypilot_batch LOGIN BYPASSRLS;   -- tâches planifiées
            END IF;
        END $$
    """)


def _tables() -> None:
    op.execute("""
        CREATE TABLE parametres_consultant (
            consultant_id          INTEGER PRIMARY KEY REFERENCES utilisateur(id) ON DELETE CASCADE,
            seuil_score            SMALLINT NOT NULL DEFAULT 40,
            seuil_urgence_eur      NUMERIC(14, 2) NOT NULL DEFAULT 50000,
            delai_urgence_jours    SMALLINT NOT NULL DEFAULT 60,
            montant_reference_eur  NUMERIC(14, 2) NOT NULL DEFAULT 100000,
            max_alertes_par_jour   SMALLINT,
            dispositifs_suivis     TEXT[] NOT NULL DEFAULT ARRAY['CIR', 'CII', 'JEI'],
            inclure_sans_client    BOOLEAN NOT NULL DEFAULT false,
            relance_heures         SMALLINT NOT NULL DEFAULT 24,
            nb_relances_max        SMALLINT NOT NULL DEFAULT 2,
            mis_a_jour_le          TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_param_seuil_score    CHECK (seuil_score BETWEEN 0 AND 100),
            CONSTRAINT ck_param_seuil_urgence  CHECK (seuil_urgence_eur >= 0),
            CONSTRAINT ck_param_delai_urgence  CHECK (delai_urgence_jours BETWEEN 1 AND 365),
            CONSTRAINT ck_param_montant_ref    CHECK (montant_reference_eur > 0),
            CONSTRAINT ck_param_max_jour       CHECK (max_alertes_par_jour IS NULL OR max_alertes_par_jour >= 1),
            CONSTRAINT ck_param_dispositifs    CHECK (dispositifs_suivis <@ ARRAY['CIR', 'CII', 'JEI']),
            CONSTRAINT ck_param_relance_h      CHECK (relance_heures BETWEEN 1 AND 168),
            CONSTRAINT ck_param_nb_relances    CHECK (nb_relances_max BETWEEN 0 AND 10)
        )
    """)

    op.execute("""
        CREATE TABLE alerte (
            id                   BIGSERIAL PRIMARY KEY,
            consultant_id        INTEGER NOT NULL REFERENCES utilisateur(id),
            mesure_id            INTEGER NOT NULL REFERENCES mesure(id),
            phase                TEXT NOT NULL,
            niveau               TEXT NOT NULL,
            score                NUMERIC(5, 2) NOT NULL,
            statut_mesure        TEXT NOT NULL,
            aide_exposee_eur     NUMERIC(14, 2) NOT NULL DEFAULT 0,
            ecart_eur            NUMERIC(14, 2),
            nb_clients           INTEGER NOT NULL DEFAULT 0,
            clients_concernes    JSONB NOT NULL DEFAULT '[]'::jsonb,
            jours_restants       INTEGER,
            titre                TEXT NOT NULL,
            resume               TEXT,
            detail_score         JSONB NOT NULL DEFAULT '{}'::jsonb,
            version              INTEGER NOT NULL DEFAULT 1,
            nb_relances          SMALLINT NOT NULL DEFAULT 0,
            derniere_relance_le  TIMESTAMPTZ,
            cree_le              TIMESTAMPTZ NOT NULL DEFAULT now(),
            mis_a_jour_le        TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_alerte_regroupement UNIQUE (consultant_id, mesure_id, phase),
            CONSTRAINT ck_alerte_phase  CHECK (phase IN ('changement', 'impact')),
            CONSTRAINT ck_alerte_niveau CHECK (niveau IN ('information', 'urgent')),
            CONSTRAINT ck_alerte_score  CHECK (score BETWEEN 0 AND 100)
        )
    """)
    op.execute("CREATE INDEX idx_alerte_consultant ON alerte (consultant_id, mis_a_jour_le)")

    op.execute("""
        CREATE TABLE lecture_alerte (
            alerte_id      BIGINT NOT NULL REFERENCES alerte(id) ON DELETE CASCADE,
            consultant_id  INTEGER NOT NULL REFERENCES utilisateur(id),
            version_lue    INTEGER NOT NULL,
            lu_le          TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (alerte_id, consultant_id)
        )
    """)

    op.execute("""
        CREATE TABLE avis_alerte (
            alerte_id      BIGINT NOT NULL REFERENCES alerte(id) ON DELETE CASCADE,
            consultant_id  INTEGER NOT NULL REFERENCES utilisateur(id),
            utile          BOOLEAN NOT NULL,
            motif          TEXT,
            commentaire    TEXT,
            donne_le       TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (alerte_id, consultant_id),
            CONSTRAINT ck_avis_motif CHECK (motif IN ('deja_connu', 'client_non_concerne',
                'montant_trop_faible', 'trop_tot', 'information_erronee', 'autre')),
            CONSTRAINT ck_motif_si_pas_utile CHECK (utile OR motif IS NOT NULL)
        )
    """)

    op.execute("""
        CREATE TABLE action_type (
            code             TEXT PRIMARY KEY,
            libelle          TEXT NOT NULL,
            declencheur      TEXT NOT NULL,
            gabarit          TEXT NOT NULL,
            priorite_defaut  SMALLINT NOT NULL DEFAULT 50,
            actif            BOOLEAN NOT NULL DEFAULT true,
            CONSTRAINT ck_action_type_priorite CHECK (priorite_defaut BETWEEN 0 AND 100)
        )
    """)

    # Pas de colonne « statut » : l'état d'une action = sa dernière ligne de journal_decision (lot 5).
    op.execute("""
        CREATE TABLE action (
            id              BIGSERIAL PRIMARY KEY,
            alerte_id       BIGINT NOT NULL REFERENCES alerte(id) ON DELETE CASCADE,
            client_id       INTEGER NOT NULL REFERENCES client(id),
            consultant_id   INTEGER NOT NULL REFERENCES utilisateur(id),
            action_type     TEXT NOT NULL REFERENCES action_type(code),
            texte           TEXT NOT NULL,
            score_priorite  NUMERIC(5, 2) NOT NULL DEFAULT 0,
            echeance        DATE,
            cree_le         TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_action_score CHECK (score_priorite BETWEEN 0 AND 100)
        )
    """)
    op.execute("CREATE INDEX idx_action_consultant ON action (consultant_id)")


def _triggers() -> None:
    statuts = ", ".join(f"'{s}'" for s in STATUTS_VOTES)
    # Contrainte A5 : pas d'action sur un texte non voté.
    op.execute(f"""
        CREATE FUNCTION f_action_mesure_votee() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE
            v_statut TEXT;
        BEGIN
            SELECT m.statut INTO v_statut
            FROM alerte a JOIN mesure m ON m.id = a.mesure_id
            WHERE a.id = NEW.alerte_id;

            IF v_statut IS NULL OR v_statut NOT IN ({statuts}) THEN
                RAISE EXCEPTION 'A5 : action interdite sur une mesure non votée (statut = %)', v_statut
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER trg_action_mesure_votee
            BEFORE INSERT OR UPDATE OF alerte_id ON action
            FOR EACH ROW EXECUTE FUNCTION f_action_mesure_votee()
    """)

    op.execute("""
        CREATE FUNCTION f_touch_mis_a_jour() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            NEW.mis_a_jour_le := now();
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER trg_parametres_touch BEFORE UPDATE ON parametres_consultant
            FOR EACH ROW EXECUTE FUNCTION f_touch_mis_a_jour()
    """)


def _rls() -> None:
    """Un consultant ne voit que son portefeuille. Un seul rôle : le consultant.

    L'API ouvre chaque transaction avec ``set_config('app.consultant_id', '<id>', true)``
    (voir ``depot.ouvrir_contexte_consultant``) et se connecte avec ``leypilot_app``
    (ni superutilisateur ni propriétaire des tables, sinon la RLS est contournée).
    """
    op.execute("""
        CREATE FUNCTION app_consultant_id() RETURNS INTEGER
        LANGUAGE sql STABLE AS $$
            SELECT NULLIF(current_setting('app.consultant_id', true), '')::INTEGER
        $$
    """)

    # --- droits ---------------------------------------------------------
    op.execute("GRANT USAGE ON SCHEMA public TO leypilot_app, leypilot_batch")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO leypilot_batch")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO leypilot_app, leypilot_batch")
    op.execute("GRANT SELECT ON client, mesure, utilisateur, action_type, action TO leypilot_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON parametres_consultant, lecture_alerte, avis_alerte TO leypilot_app")
    op.execute("GRANT SELECT, UPDATE ON alerte TO leypilot_app")
    op.execute("""
        DO $$ BEGIN
            IF to_regclass('public.impact') IS NOT NULL THEN
                EXECUTE 'GRANT SELECT ON impact TO leypilot_app';
            END IF;
            IF to_regclass('public.journal_decision') IS NOT NULL THEN
                EXECUTE 'GRANT SELECT ON journal_decision TO leypilot_app';
            END IF;
        END $$
    """)

    # --- politiques -----------------------------------------------------
    # Tables des autres lots : la politique est posée ici (confiée au lot 4).
    op.execute("ALTER TABLE client ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY p_client_portefeuille ON client
            USING (consultant_id = app_consultant_id())
    """)
    op.execute("""
        DO $$ BEGIN
            IF to_regclass('public.impact') IS NOT NULL THEN
                EXECUTE 'ALTER TABLE impact ENABLE ROW LEVEL SECURITY';
                EXECUTE $p$
                    CREATE POLICY p_impact_portefeuille ON impact
                    USING (EXISTS (SELECT 1 FROM client c
                                   WHERE c.id = impact.client_id
                                     AND c.consultant_id = app_consultant_id()))
                $p$;
            END IF;
        END $$
    """)

    # Tables du lot 4
    for table in ("parametres_consultant", "alerte", "lecture_alerte", "avis_alerte", "action"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY p_{table}_soi ON {table}
                USING (consultant_id = app_consultant_id())
                WITH CHECK (consultant_id = app_consultant_id())
        """)


def _catalogue_actions() -> None:
    """Catalogue initial. Emplacements {montant}, {delai}, {client}, {dispositif} remplis par
    gabarit : le LLM ne produit jamais le montant."""
    op.execute("""
        INSERT INTO action_type (code, libelle, declencheur, gabarit, priorite_defaut) VALUES
         ('prevenir_client', 'Prévenir le client', 'toute mesure votée touchant le client',
          'Informer {client} de la modification du {dispositif} : {montant} € en jeu, entrée en vigueur dans {delai} jours.', 60),
         ('anticiper_depenses', 'Avancer les dépenses éligibles', 'baisse de taux ou de plafond avec date d''effet future',
          'Étudier avec {client} l''engagement de dépenses {dispositif} avant l''entrée en vigueur ({delai} jours) : {montant} € en jeu.', 80),
         ('etudier_reroutage', 'Étudier un autre dispositif', 'piste G3 fournie par P3',
          'Piste à étudier pour {client} : basculer une partie des dépenses du {dispositif} vers un autre dispositif ({montant} € en jeu).', 50),
         ('mettre_a_jour_profil', 'Compléter le profil client', 'profil incomplet',
          'Le profil de {client} est incomplet : impossible de chiffrer l''effet de la mesure {dispositif}. Compléter avant {delai} jours.', 40),
         ('verifier_eligibilite', 'Revérifier l''éligibilité', 'modification des conditions (âge JEI, taille, seuil)',
          'Revérifier l''éligibilité de {client} au {dispositif} suite au changement des conditions (entrée en vigueur dans {delai} jours).', 70)
    """)
