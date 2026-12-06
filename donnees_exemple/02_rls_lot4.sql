-- =============================================================================
-- Leypilot · Lot 4 · Row-Level Security : un consultant ne voit QUE son portefeuille
--
-- Principe : l'API (P5) ouvre chaque transaction avec
--     SET LOCAL app.consultant_id = '<id du JWT>';
--     SET LOCAL app.role          = 'consultant' | 'expert';
-- et se connecte avec le rôle PostgreSQL « leypilot_app » (pas superutilisateur,
-- pas propriétaire des tables : sinon RLS est contourné).
-- Les tâches planifiées (génération d'alertes) utilisent « leypilot_batch »,
-- qui a BYPASSRLS.
-- =============================================================================

BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leypilot_app') THEN
        CREATE ROLE leypilot_app LOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'leypilot_batch') THEN
        CREATE ROLE leypilot_batch LOGIN BYPASSRLS;
    END IF;
END $$;

GRANT USAGE ON SCHEMA public TO leypilot_app, leypilot_batch;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO leypilot_batch;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO leypilot_app, leypilot_batch;

GRANT SELECT                         ON client, client_dispositif, v_exposition_client, mesure, action_type, utilisateur TO leypilot_app;
GRANT SELECT, INSERT, UPDATE         ON parametres_consultant TO leypilot_app;
GRANT SELECT, UPDATE                 ON alerte TO leypilot_app;
GRANT SELECT, INSERT, UPDATE         ON lecture_alerte, avis_alerte TO leypilot_app;
GRANT SELECT, INSERT, UPDATE         ON action TO leypilot_app;

-- La vue doit respecter la RLS des tables sous-jacentes (PostgreSQL >= 15)
ALTER VIEW v_exposition_client SET (security_invoker = true);

-- Fonctions utilitaires : lecture du contexte de session
CREATE OR REPLACE FUNCTION app_consultant_id() RETURNS BIGINT
LANGUAGE sql STABLE AS $$
    SELECT NULLIF(current_setting('app.consultant_id', true), '')::BIGINT
$$;

CREATE OR REPLACE FUNCTION app_est_expert() RETURNS BOOLEAN
LANGUAGE sql STABLE AS $$
    SELECT coalesce(current_setting('app.role', true), '') = 'expert'
$$;

-- ---------------------------------------------------------------- client
ALTER TABLE client ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_client_portefeuille ON client;
CREATE POLICY p_client_portefeuille ON client
    USING (consultant_id = app_consultant_id() OR app_est_expert());

ALTER TABLE client_dispositif ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_client_dispositif_portefeuille ON client_dispositif;
CREATE POLICY p_client_dispositif_portefeuille ON client_dispositif
    USING (EXISTS (SELECT 1 FROM client c
                   WHERE c.id = client_dispositif.client_id
                     AND (c.consultant_id = app_consultant_id() OR app_est_expert())));

-- ---------------------------------------------------------------- paramètres
ALTER TABLE parametres_consultant ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_parametres_soi ON parametres_consultant;
CREATE POLICY p_parametres_soi ON parametres_consultant
    USING (consultant_id = app_consultant_id())
    WITH CHECK (consultant_id = app_consultant_id());

-- ---------------------------------------------------------------- alerte
ALTER TABLE alerte ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_alerte_portefeuille ON alerte;
CREATE POLICY p_alerte_portefeuille ON alerte
    USING (consultant_id = app_consultant_id() OR app_est_expert())
    WITH CHECK (consultant_id = app_consultant_id());

ALTER TABLE lecture_alerte ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_lecture_soi ON lecture_alerte;
CREATE POLICY p_lecture_soi ON lecture_alerte
    USING (consultant_id = app_consultant_id())
    WITH CHECK (consultant_id = app_consultant_id());

ALTER TABLE avis_alerte ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_avis_soi ON avis_alerte;
CREATE POLICY p_avis_soi ON avis_alerte
    USING (consultant_id = app_consultant_id() OR app_est_expert())
    WITH CHECK (consultant_id = app_consultant_id());

-- ---------------------------------------------------------------- action
ALTER TABLE action ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_action_portefeuille ON action;
CREATE POLICY p_action_portefeuille ON action
    USING (consultant_id = app_consultant_id() OR app_est_expert())
    WITH CHECK (consultant_id = app_consultant_id());

-- ---------------------------------------------------------------- impact (table P3)
-- Appliquée seulement si la table existe déjà (elle appartient à P3).
DO $$
BEGIN
    IF to_regclass('public.impact') IS NOT NULL THEN
        EXECUTE 'ALTER TABLE impact ENABLE ROW LEVEL SECURITY';
        EXECUTE 'DROP POLICY IF EXISTS p_impact_portefeuille ON impact';
        EXECUTE $p$
            CREATE POLICY p_impact_portefeuille ON impact
            USING (EXISTS (SELECT 1 FROM client c
                           WHERE c.id = impact.client_id
                             AND (c.consultant_id = app_consultant_id() OR app_est_expert())))
        $p$;
        EXECUTE 'GRANT SELECT ON impact TO leypilot_app';
    END IF;
END $$;

COMMIT;
