-- Test d'isolement des portefeuilles (RLS), contrainte A5 et liste d'actions / journal de décisions.
-- Prérequis : migration du lot 4 jouée + (sur base de test) stubs_autres_lots.sql et donnees_test.sql.
-- Lancer :  psql -d <base> -v ON_ERROR_STOP=1 -f tests/sql/test_rls_lot4.sql
-- Tout est annulé à la fin (ROLLBACK). Une erreur « ÉCHEC » = test raté.

BEGIN;

INSERT INTO alerte (consultant_id, mesure_id, phase, niveau, score, statut_mesure, titre)
SELECT 1, id, 'changement', 'urgent', 70, 'votee_definitivement', 'c1' FROM mesure WHERE dispositif = 'CII';
INSERT INTO alerte (consultant_id, mesure_id, phase, niveau, score, statut_mesure, titre)
SELECT 2, id, 'changement', 'information', 50, 'votee_definitivement', 'c2' FROM mesure WHERE dispositif = 'CII';

SET LOCAL ROLE leypilot_app;

-- ---------------------------------------------------------------- consultant 1
SELECT set_config('app.consultant_id', '1', true) \gset
DO $$
DECLARE n_autres INT; n_miens INT;
BEGIN
    SELECT count(*) FILTER (WHERE consultant_id <> 1), count(*) FILTER (WHERE consultant_id = 1)
      INTO n_autres, n_miens FROM client;
    IF n_miens = 0 THEN RAISE EXCEPTION 'ÉCHEC : le consultant 1 ne voit pas ses clients'; END IF;
    IF n_autres > 0 THEN RAISE EXCEPTION 'ÉCHEC : le consultant 1 voit % client(s) d''un autre', n_autres; END IF;
    IF EXISTS (SELECT 1 FROM alerte WHERE consultant_id <> 1) THEN RAISE EXCEPTION 'ÉCHEC : alertes d''un autre visibles'; END IF;
    IF EXISTS (SELECT 1 FROM impact i JOIN client c ON c.id = i.client_id WHERE c.consultant_id <> 1) THEN
        RAISE EXCEPTION 'ÉCHEC : impacts d''un autre portefeuille visibles'; END IF;
    IF (SELECT count(*) FROM impact) <> 3 THEN RAISE EXCEPTION 'ÉCHEC : le consultant 1 doit voir ses 3 impacts, pas plus'; END IF;
    RAISE NOTICE 'OK 1 — consultant 1 : % clients, aucun autre portefeuille (client, impact, alerte)', n_miens;
END $$;

DO $$
BEGIN
    BEGIN
        INSERT INTO parametres_consultant (consultant_id, seuil_score) VALUES (2, 90);
        RAISE EXCEPTION 'ÉCHEC : le consultant 1 a pu écrire les paramètres du consultant 2';
    EXCEPTION WHEN insufficient_privilege THEN
        RAISE NOTICE 'OK 2 — écriture des paramètres d''un autre refusée';
    END;
END $$;

-- ---------------------------------------------------------------- consultant 2
SELECT set_config('app.consultant_id', '2', true) \gset
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM client WHERE raison_sociale LIKE 'Client B%') THEN
        RAISE EXCEPTION 'ÉCHEC : le consultant 2 voit le client B'; END IF;
    RAISE NOTICE 'OK 3 — le consultant 2 ne voit pas le client B';
END $$;

-- ---------------------------------------------------------------- sans contexte, ou rôle « expert » inventé
SELECT set_config('app.consultant_id', '', true) \gset
SELECT set_config('app.role', 'expert', true) \gset
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM client) OR EXISTS (SELECT 1 FROM alerte) THEN
        RAISE EXCEPTION 'ÉCHEC : sans consultant_id, des lignes sont visibles (même avec app.role = expert)'; END IF;
    RAISE NOTICE 'OK 4 — sans contexte, rien n''est visible ; app.role = expert ne donne aucun droit';
END $$;

RESET ROLE;

-- ---------------------------------------------------------------- A5
DO $$
DECLARE v_alerte BIGINT; v_client INT; v_mesure INT;
BEGIN
    SELECT id INTO v_client FROM client WHERE raison_sociale LIKE 'Client B%';
    SELECT a.id, a.mesure_id INTO v_alerte, v_mesure FROM alerte a WHERE consultant_id = 1;

    UPDATE mesure SET statut = 'adoptee_premiere_lecture' WHERE id = v_mesure;
    BEGIN
        INSERT INTO action (alerte_id, client_id, consultant_id, action_type, texte)
        VALUES (v_alerte, v_client, 1, 'prevenir_client', 'test');
        RAISE EXCEPTION 'ÉCHEC : action acceptée sur une mesure non votée';
    EXCEPTION WHEN check_violation THEN
        RAISE NOTICE 'OK 5 — A5 : action refusée sur une mesure non votée';
    END;

    UPDATE mesure SET statut = 'votee_definitivement' WHERE id = v_mesure;
    INSERT INTO action (alerte_id, client_id, consultant_id, action_type, texte, score_priorite)
    VALUES (v_alerte, v_client, 1, 'prevenir_client', 'a1 jamais décidée', 60),
           (v_alerte, v_client, 1, 'anticiper_depenses', 'a2 reportée échue', 80),
           (v_alerte, v_client, 1, 'etudier_reroutage', 'a3 reportée future', 50),
           (v_alerte, v_client, 1, 'verifier_eligibilite', 'a4 acceptée', 70),
           (v_alerte, v_client, 1, 'mettre_a_jour_profil', 'a5 reportée puis acceptée', 40);
    RAISE NOTICE 'OK 6 — A5 : actions acceptées une fois la mesure votée';
END $$;

-- ---------------------------------------------------------------- journal de décisions (lot 5)
INSERT INTO journal_decision (action_id, decision, reporter_au, decide_le)
SELECT id, 'reporter', current_date - 1, now() - interval '3 day' FROM action WHERE texte LIKE 'a2%';
INSERT INTO journal_decision (action_id, decision, reporter_au, decide_le)
SELECT id, 'reporter', current_date + 5, now() - interval '3 day' FROM action WHERE texte LIKE 'a3%';
INSERT INTO journal_decision (action_id, decision, decide_le)
SELECT id, 'accepter', now() - interval '2 day' FROM action WHERE texte LIKE 'a4%';
-- a5 : reportée (échue) puis ensuite acceptée -> la DERNIÈRE décision compte, elle sort de la liste
INSERT INTO journal_decision (action_id, decision, reporter_au, decide_le)
SELECT id, 'reporter', current_date - 2, now() - interval '5 day' FROM action WHERE texte LIKE 'a5%';
INSERT INTO journal_decision (action_id, decision, decide_le)
SELECT id, 'accepter', now() - interval '1 day' FROM action WHERE texte LIKE 'a5%';

DO $$
DECLARE visibles TEXT;
BEGIN
    SELECT string_agg(left(texte, 2), ',' ORDER BY score_priorite DESC) INTO visibles FROM (
        SELECT a.texte, a.score_priorite
        FROM action a
        LEFT JOIN LATERAL (SELECT jd.decision, jd.reporter_au FROM journal_decision jd
                           WHERE jd.action_id = a.id ORDER BY jd.decide_le DESC, jd.id DESC LIMIT 1) d ON true
        WHERE a.consultant_id = 1 AND (d.decision IS NULL OR (d.decision = 'reporter' AND d.reporter_au <= current_date))
    ) x;
    IF visibles <> 'a2,a1' THEN RAISE EXCEPTION 'ÉCHEC : liste d''actions attendue a2,a1 — obtenu %', visibles; END IF;
    RAISE NOTICE 'OK 7 — journal : a2 (report échu) et a1 (jamais décidée) ; a3 (report futur), a4 et a5 (acceptées) absentes';
END $$;

ROLLBACK;
