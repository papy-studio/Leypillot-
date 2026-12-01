-- =============================================================================
-- Leypilot · Lot 4 « Alerter et agir » (S5, G1, G2, G4)
-- Schéma : portefeuille client + paramètres consultant + alertes + actions
--
-- Ordre d'exécution :
--   01_schema_lot4.sql      (ce fichier)
--   clients_fictifs.sql     (généré par leypilot/taches/generer_clients_fictifs.py)
--   03_action_types.sql     (catalogue des actions types)
--   02_rls_lot4.sql         (isolement des portefeuilles — rôles et politiques)
--   test_rls_lot4.sql       (preuve d'isolement + contrainte A5, sans rien modifier)
--
-- Propriété des tables (règle « une table, un propriétaire ») :
--   * client, client_dispositif ......... P3 dans la répartition — rédigées ici
--                                          par P4, à transférer / valider avec P3
--   * parametres_consultant, alerte,
--     lecture_alerte, avis_alerte,
--     action, action_type ............... P4
--   * utilisateur (P5) et mesure (P2) ... STUBS minimaux ci-dessous, créés
--                                          seulement s'ils n'existent pas encore,
--                                          pour pouvoir tester le lot 4 seul.
-- Toute évolution passe par P5 (schéma global / Alembic).
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- STUB P5 · utilisateur (consultants et experts)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS utilisateur (
    id          BIGSERIAL PRIMARY KEY,
    email       TEXT NOT NULL UNIQUE,
    nom         TEXT NOT NULL,
    role        TEXT NOT NULL CHECK (role IN ('consultant', 'expert')),
    cree_le     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- -----------------------------------------------------------------------------
-- STUB P2 · mesure (seules les colonnes lues par le lot 4)
-- La machine à états réelle est fixée par P2 ; les statuts ci-dessous sont
-- ceux que le lot 4 sait interpréter (voir leypilot/alertes/seuil.py).
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS mesure (
    id                   TEXT PRIMARY KEY,           -- identifiant stable fourni par P2
    dispositif           TEXT NOT NULL CHECK (dispositif IN ('CIR', 'CII', 'JEI')),
    parametre            TEXT NOT NULL,              -- ex. 'taux', 'plafond_depenses'
    ancienne_valeur      TEXT,
    nouvelle_valeur      TEXT,
    statut               TEXT NOT NULL,
    date_entree_vigueur  DATE,
    date_certaine        BOOLEAN NOT NULL DEFAULT FALSE,
    resume               TEXT,
    a_verifier           BOOLEAN NOT NULL DEFAULT FALSE,
    mis_a_jour_le        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- -----------------------------------------------------------------------------
-- client · profil d'une entreprise du portefeuille
-- Champs alignés sur le dictionnaire de données client (à valider avec l'expert).
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS client (
    id                    BIGSERIAL PRIMARY KEY,
    code                  TEXT NOT NULL UNIQUE,          -- ex. 'CLI-B' pour le fil rouge
    consultant_id         BIGINT NOT NULL REFERENCES utilisateur(id),
    raison_sociale        TEXT NOT NULL,
    siren                 CHAR(9) UNIQUE CHECK (siren ~ '^[0-9]{9}$'),
    taille                TEXT CHECK (taille IN ('TPE', 'PME', 'ETI', 'GE')),
    effectif              INTEGER CHECK (effectif >= 0),
    chiffre_affaires_eur  NUMERIC(14, 2) CHECK (chiffre_affaires_eur >= 0),
    total_bilan_eur       NUMERIC(14, 2) CHECK (total_bilan_eur >= 0),
    date_creation         DATE,                          -- utile pour la JEI (âge < 8 ans)
    secteur_naf           TEXT,                          -- code NAF, ex. '62.01Z'
    cloture_exercice      CHAR(5) DEFAULT '12-31'        -- 'MM-JJ'
                          CHECK (cloture_exercice ~ '^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$'),
    profil_complet        BOOLEAN GENERATED ALWAYS AS (
                              taille IS NOT NULL AND effectif IS NOT NULL
                              AND chiffre_affaires_eur IS NOT NULL
                              AND date_creation IS NOT NULL
                          ) STORED,
    cree_le               TIMESTAMPTZ NOT NULL DEFAULT now(),
    mis_a_jour_le         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_client_consultant ON client (consultant_id);

-- -----------------------------------------------------------------------------
-- client_dispositif · une ligne par client, dispositif et année déclarée
-- aide_declaree_eur = montant DÉCLARÉ (donnée client), jamais un montant
-- calculé par le LLM. C'est l'« aide exposée » utilisée en phase 1.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS client_dispositif (
    client_id               BIGINT NOT NULL REFERENCES client(id) ON DELETE CASCADE,
    dispositif              TEXT   NOT NULL CHECK (dispositif IN ('CIR', 'CII', 'JEI')),
    annee                   SMALLINT NOT NULL CHECK (annee BETWEEN 2000 AND 2100),
    depenses_eligibles_eur  NUMERIC(14, 2) CHECK (depenses_eligibles_eur >= 0),
    taux_applique           NUMERIC(5, 4)  CHECK (taux_applique BETWEEN 0 AND 1),
    aide_declaree_eur       NUMERIC(14, 2) CHECK (aide_declaree_eur >= 0),
    PRIMARY KEY (client_id, dispositif, annee)
);

-- Vue pratique : dernière déclaration connue par client et dispositif
CREATE OR REPLACE VIEW v_exposition_client AS
SELECT DISTINCT ON (cd.client_id, cd.dispositif)
       c.consultant_id,
       c.id   AS client_id,
       c.code AS client_code,
       c.raison_sociale,
       c.profil_complet,
       cd.dispositif,
       cd.annee,
       cd.depenses_eligibles_eur,
       cd.taux_applique,
       cd.aide_declaree_eur AS aide_exposee_eur
FROM client c
JOIN client_dispositif cd ON cd.client_id = c.id
ORDER BY cd.client_id, cd.dispositif, cd.annee DESC;

-- -----------------------------------------------------------------------------
-- parametres_consultant · seuils réglables par chaque consultant
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS parametres_consultant (
    consultant_id          BIGINT PRIMARY KEY REFERENCES utilisateur(id) ON DELETE CASCADE,
    -- filtre : une mesure n'est notifiée que si son score (0-100) atteint ce seuil
    seuil_score            SMALLINT NOT NULL DEFAULT 40 CHECK (seuil_score BETWEEN 0 AND 100),
    -- urgence : aide exposée (EUR) à partir de laquelle l'alerte devient « urgente »
    seuil_urgence_eur      NUMERIC(14, 2) NOT NULL DEFAULT 50000 CHECK (seuil_urgence_eur >= 0),
    -- urgence : nombre de jours avant entrée en vigueur sous lequel on est « urgent »
    delai_urgence_jours    SMALLINT NOT NULL DEFAULT 60 CHECK (delai_urgence_jours BETWEEN 1 AND 365),
    -- montant qui vaut « exposition maximale » dans le score
    montant_reference_eur  NUMERIC(14, 2) NOT NULL DEFAULT 100000 CHECK (montant_reference_eur > 0),
    -- volume : nombre maximal de nouvelles alertes par jour (NULL = pas de plafond)
    max_alertes_par_jour   SMALLINT CHECK (max_alertes_par_jour IS NULL OR max_alertes_par_jour >= 1),
    dispositifs_suivis     TEXT[] NOT NULL DEFAULT ARRAY['CIR', 'CII', 'JEI']
                           CHECK (dispositifs_suivis <@ ARRAY['CIR', 'CII', 'JEI']),
    -- notifier aussi les mesures qui ne touchent aucun client du portefeuille
    inclure_sans_client    BOOLEAN NOT NULL DEFAULT FALSE,
    relance_heures         SMALLINT NOT NULL DEFAULT 24 CHECK (relance_heures BETWEEN 1 AND 168),
    nb_relances_max        SMALLINT NOT NULL DEFAULT 2  CHECK (nb_relances_max BETWEEN 0 AND 10),
    mis_a_jour_le          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- -----------------------------------------------------------------------------
-- alerte · une alerte par (consultant, mesure, phase) = regroupement
-- Chaque nouvelle étape de la mesure MET À JOUR l'alerte (version + 1)
-- au lieu d'en créer une nouvelle.
--   phase 'changement' : la loi bouge (phase 1, avant chiffrage)
--   phase 'impact'     : impact chiffré par P3 (phase 2)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alerte (
    id                  BIGSERIAL PRIMARY KEY,
    consultant_id       BIGINT NOT NULL REFERENCES utilisateur(id),
    mesure_id           TEXT   NOT NULL REFERENCES mesure(id),
    phase               TEXT   NOT NULL CHECK (phase IN ('changement', 'impact')),
    niveau              TEXT   NOT NULL CHECK (niveau IN ('information', 'urgent')),
    score               NUMERIC(5, 2) NOT NULL CHECK (score BETWEEN 0 AND 100),
    statut_mesure       TEXT   NOT NULL,
    aide_exposee_eur    NUMERIC(14, 2) NOT NULL DEFAULT 0,
    ecart_eur           NUMERIC(14, 2),                 -- phase 2 uniquement (vient de P3)
    nb_clients          INTEGER NOT NULL DEFAULT 0,
    clients_concernes   JSONB  NOT NULL DEFAULT '[]',   -- [{client_id, code, aide_exposee_eur}]
    jours_restants      INTEGER,
    titre               TEXT   NOT NULL,
    resume              TEXT,
    detail_score        JSONB  NOT NULL DEFAULT '{}',   -- composantes du score (explicabilité)
    version             INTEGER NOT NULL DEFAULT 1,
    nb_relances         SMALLINT NOT NULL DEFAULT 0,
    derniere_relance_le TIMESTAMPTZ,
    cree_le             TIMESTAMPTZ NOT NULL DEFAULT now(),
    mis_a_jour_le       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_alerte_regroupement UNIQUE (consultant_id, mesure_id, phase)
);
CREATE INDEX IF NOT EXISTS idx_alerte_consultant ON alerte (consultant_id, mis_a_jour_le DESC);

-- -----------------------------------------------------------------------------
-- lecture_alerte · suivi de lecture (quelle version a été lue)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS lecture_alerte (
    alerte_id      BIGINT NOT NULL REFERENCES alerte(id) ON DELETE CASCADE,
    consultant_id  BIGINT NOT NULL REFERENCES utilisateur(id),
    version_lue    INTEGER NOT NULL,
    lu_le          TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (alerte_id, consultant_id)
);

-- -----------------------------------------------------------------------------
-- avis_alerte · « Utile » / « Pas utile » + motif
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS avis_alerte (
    alerte_id      BIGINT NOT NULL REFERENCES alerte(id) ON DELETE CASCADE,
    consultant_id  BIGINT NOT NULL REFERENCES utilisateur(id),
    utile          BOOLEAN NOT NULL,
    motif          TEXT CHECK (motif IN (
                       'deja_connu', 'client_non_concerne', 'montant_trop_faible',
                       'trop_tot', 'information_erronee', 'autre')),
    commentaire    TEXT,
    donne_le       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (alerte_id, consultant_id),
    CONSTRAINT ck_motif_si_pas_utile CHECK (utile OR motif IS NOT NULL)
);

-- -----------------------------------------------------------------------------
-- action_type · catalogue des actions types (G4)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS action_type (
    code              TEXT PRIMARY KEY,
    libelle           TEXT NOT NULL,
    declencheur       TEXT NOT NULL,       -- condition lisible, ex. 'baisse_taux'
    gabarit           TEXT NOT NULL,       -- emplacements {montant}, {delai}, {client}, {dispositif}
    priorite_defaut   SMALLINT NOT NULL DEFAULT 50 CHECK (priorite_defaut BETWEEN 0 AND 100),
    actif             BOOLEAN NOT NULL DEFAULT TRUE
);

-- -----------------------------------------------------------------------------
-- action · action proposée sur un client suite à une alerte
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS action (
    id               BIGSERIAL PRIMARY KEY,
    alerte_id        BIGINT NOT NULL REFERENCES alerte(id) ON DELETE CASCADE,
    client_id        BIGINT NOT NULL REFERENCES client(id),
    consultant_id    BIGINT NOT NULL REFERENCES utilisateur(id),
    action_type      TEXT   NOT NULL REFERENCES action_type(code),
    texte            TEXT   NOT NULL,
    score_priorite   NUMERIC(5, 2) NOT NULL DEFAULT 0 CHECK (score_priorite BETWEEN 0 AND 100),
    echeance         DATE,
    statut           TEXT   NOT NULL DEFAULT 'proposee'
                     CHECK (statut IN ('proposee', 'acceptee', 'reportee', 'rejetee', 'faite')),
    cree_le          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_action_consultant ON action (consultant_id, statut);

-- -----------------------------------------------------------------------------
-- Contrainte A5 : pas d'action sur un texte non voté.
-- (Règle portée par P2, appliquée ici car la table action appartient à P4.)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION f_action_mesure_votee() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_statut TEXT;
BEGIN
    SELECT m.statut INTO v_statut
    FROM alerte a JOIN mesure m ON m.id = a.mesure_id
    WHERE a.id = NEW.alerte_id;

    IF v_statut IS NULL OR v_statut NOT IN
       ('votee_definitivement', 'promulguee', 'publiee_jo', 'en_vigueur') THEN
        RAISE EXCEPTION 'A5 : action interdite sur une mesure non votée (statut = %)', v_statut
              USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_action_mesure_votee ON action;
CREATE TRIGGER trg_action_mesure_votee
    BEFORE INSERT OR UPDATE OF alerte_id ON action
    FOR EACH ROW EXECUTE FUNCTION f_action_mesure_votee();

-- Horodatage automatique
CREATE OR REPLACE FUNCTION f_touch_mis_a_jour() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.mis_a_jour_le := now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_client_touch ON client;
CREATE TRIGGER trg_client_touch BEFORE UPDATE ON client
    FOR EACH ROW EXECUTE FUNCTION f_touch_mis_a_jour();

DROP TRIGGER IF EXISTS trg_parametres_touch ON parametres_consultant;
CREATE TRIGGER trg_parametres_touch BEFORE UPDATE ON parametres_consultant
    FOR EACH ROW EXECUTE FUNCTION f_touch_mis_a_jour();

COMMIT;
