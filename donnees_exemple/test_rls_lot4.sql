-- =============================================================================
-- Test d'isolement des portefeuilles (RLS) et de la contrainte A5.
-- Prérequis : 01_schema_lot4.sql, clients_fictifs.sql, 03_action_types.sql, 02_rls_lot4.sql
-- Lancer :  psql -d leypilot -v ON_ERROR_STOP=1 -f donnees_exemple/test_rls_lot4.sql
-- Tout se passe dans une transaction annulée à la fin : la base n'est pas modifiée.
-- Une erreur « ÉCHEC » = test raté.
-- =============================================================================

BEGIN;

-- Jeu d'essai : la mesure du fil rouge, non votée puis votée, et une alerte par consultant
INSERT INTO mesure (id, dispositif, parametre, ancienne_valeur, nouvelle_valeur, statut, date_entree_vigueur)
VALUES ('TEST-CII-TAUX', 'CII', 'taux', '30 %', '20 %', 'adoptee_premiere_lecture', current_date + 42);

INSERT INTO alerte (consultant_id, mesure_id, phase, niveau, score, statut_mesure, titre)
VALUES (1, 'TEST-CII-TAUX', 'changement', 'information', 60, 'adoptee_premiere_lecture', 'test c1'),
       (2, 'TEST-CII-TAUX', 'changement', 'information', 60, 'adoptee_premiere_lecture', 'test c2');

-- ---------------------------------------------------------------- 1. consultant 1
SET LOCAL ROLE leypilot_app;
SELECT set_config('app.consultant_id', '1', true), set_config('app.role', 'consultant', true);

DO $$
DECLARE n_autres INT; n_miens INT; n_alertes_autres INT; n_expo_autres INT;
BEGIN
    SELECT count(*) FILTER (WHERE consultant_id <> 1), count(*) FILTER (WHERE consultant_id = 1)
      INTO n_autres, n_miens FROM client;
    SELECT count(*) INTO n_alertes_autres FROM alerte WHERE consultant_id <> 1;
    SELECT count(*) INTO n_expo_autres FROM v_exposition_client WHERE consultant_id <> 1;

    IF n_miens = 0 THEN RAISE EXCEPTION 'ÉCHEC : le consultant 1 ne voit pas ses propres clients'; END IF;
    IF n_autres > 0 THEN RAISE EXCEPTION 'ÉCHEC : le consultant 1 voit % client(s) d''un autre', n_autres; END IF;
    IF n_alertes_autres > 0 THEN RAISE EXCEPTION 'ÉCHEC : le consultant 1 voit les alertes d''un autre'; END IF;
    IF n_expo_autres > 0 THEN RAISE EXCEPTION 'ÉCHEC : la vue d''exposition fuit le portefeuille d''un autre'; END IF;
    IF NOT EXISTS (SELECT 1 FROM client WHERE code = 'CLI-B') THEN
        RAISE EXCEPTION 'ÉCHEC : le client B doit être visible du consultant 1';
    END IF;
    RAISE NOTICE 'OK 1 — consultant 1 : % clients visibles, 0 d''un autre portefeuille', n_miens;
END $$;

-- Le consultant 1 ne peut pas régler les paramètres du consultant 2
DO $$
BEGIN
    BEGIN
        INSERT INTO parametres_consultant (consultant_id, seuil_score) VALUES (2, 90);
        RAISE EXCEPTION 'ÉCHEC : le consultant 1 a pu écrire les paramètres du consultant 2';
    EXCEPTION WHEN insufficient_privilege THEN
        RAISE NOTICE 'OK 2 — écriture des paramètres d''un autre refusée';
    END;
END $$;

-- ---------------------------------------------------------------- 2. consultant 2
SELECT set_config('app.consultant_id', '2', true);
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM client WHERE code = 'CLI-B') THEN
        RAISE EXCEPTION 'ÉCHEC : le consultant 2 voit le client B (portefeuille du consultant 1)';
    END IF;
    RAISE NOTICE 'OK 3 — le consultant 2 ne voit pas le client B';
END $$;

-- ---------------------------------------------------------------- 3. sans contexte
SELECT set_config('app.consultant_id', '', true);
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM client) THEN
        RAISE EXCEPTION 'ÉCHEC : sans consultant_id, des clients sont visibles';
    END IF;
    RAISE NOTICE 'OK 4 — sans contexte de session, aucune ligne visible';
END $$;

-- ---------------------------------------------------------------- 4. expert
SELECT set_config('app.role', 'expert', true);
DO $$
BEGIN
    IF (SELECT count(DISTINCT consultant_id) FROM client) < 2 THEN
        RAISE EXCEPTION 'ÉCHEC : l''expert doit voir tous les portefeuilles';
    END IF;
    RAISE NOTICE 'OK 5 — l''expert voit tous les portefeuilles';
END $$;

RESET ROLE;

-- ---------------------------------------------------------------- 5. contrainte A5
DO $$
DECLARE v_alerte BIGINT; v_client BIGINT;
BEGIN
    SELECT id INTO v_alerte FROM alerte WHERE mesure_id = 'TEST-CII-TAUX' AND consultant_id = 1;
    SELECT id INTO v_client FROM client WHERE code = 'CLI-B';

    BEGIN
        INSERT INTO action (alerte_id, client_id, consultant_id, action_type, texte)
        VALUES (v_alerte, v_client, 1, 'prevenir_client', 'test');
        RAISE EXCEPTION 'ÉCHEC : action acceptée sur une mesure non votée';
    EXCEPTION WHEN check_violation THEN
        RAISE NOTICE 'OK 6 — A5 : action refusée sur une mesure non votée';
    END;

    UPDATE mesure SET statut = 'votee_definitivement' WHERE id = 'TEST-CII-TAUX';
    INSERT INTO action (alerte_id, client_id, consultant_id, action_type, texte)
    VALUES (v_alerte, v_client, 1, 'prevenir_client', 'test');
    RAISE NOTICE 'OK 7 — A5 : action acceptée une fois la mesure votée';
END $$;

ROLLBACK;
