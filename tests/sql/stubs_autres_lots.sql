-- TESTS UNIQUEMENT — ne jamais charger en base réelle.
-- Imite, avec les colonnes supposées par le lot 4, les tables des lots 2, 3 et 5 (ids entiers),
-- pour pouvoir jouer la migration du lot 4 et ses tests sur une base vide.
CREATE TABLE utilisateur (id SERIAL PRIMARY KEY, email TEXT UNIQUE NOT NULL, nom TEXT);
CREATE TABLE mesure (
    id SERIAL PRIMARY KEY, dispositif TEXT NOT NULL, parametre TEXT NOT NULL,
    ancienne_valeur TEXT, nouvelle_valeur TEXT, statut TEXT NOT NULL,
    date_entree_vigueur DATE, date_certaine BOOLEAN DEFAULT false, resume TEXT, a_verifier BOOLEAN DEFAULT false);
CREATE TABLE client (
    id SERIAL PRIMARY KEY, consultant_id INTEGER NOT NULL REFERENCES utilisateur(id), raison_sociale TEXT NOT NULL);
CREATE TABLE impact (
    id SERIAL PRIMARY KEY, mesure_id INTEGER NOT NULL REFERENCES mesure(id),
    client_id INTEGER NOT NULL REFERENCES client(id),
    aide_exposee NUMERIC(14,2), ecart NUMERIC(14,2), statut_chiffrage TEXT);
CREATE TABLE journal_decision (
    id SERIAL PRIMARY KEY, action_id BIGINT NOT NULL, decision TEXT NOT NULL,
    reporter_au DATE, decide_le TIMESTAMPTZ NOT NULL DEFAULT now());
