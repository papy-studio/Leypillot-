-- TESTS UNIQUEMENT. Fil rouge : client B (consultant 1), 40 000 € en jeu, texte voté, J-42.
INSERT INTO utilisateur (email, nom) VALUES ('c1@test', 'Consultant 1'), ('c2@test', 'Consultant 2'), ('c3@test', 'Consultant 3');
INSERT INTO mesure (dispositif, parametre, ancienne_valeur, nouvelle_valeur, statut, date_entree_vigueur, date_certaine, resume)
VALUES ('CII', 'taux', '30 %', '20 %', 'votee_definitivement', current_date + 42, true, 'Le taux du CII passe de 30 % à 20 %.'),
       ('CIR', 'plafond_depenses', '100000000', '80000000', 'deposee', current_date + 400, false, NULL);
INSERT INTO client (consultant_id, raison_sociale) VALUES (1, 'Client B — Atelier Boréal SAS'), (1, 'Client D'), (2, 'Client I');
INSERT INTO impact (mesure_id, client_id, aide_exposee, ecart, statut_chiffrage) VALUES
       (1, 1, 120000, 40000, 'chiffre'), (1, 2, 30000, 10000, 'chiffre'), (1, 3, 20000, 6000, 'chiffre'),
       (2, 1, 5000, NULL, 'en_attente');
