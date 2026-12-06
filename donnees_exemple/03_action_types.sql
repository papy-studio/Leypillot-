-- =============================================================================
-- Leypilot · Lot 4 · Catalogue initial des actions types (G4)
-- Les emplacements {montant}, {delai}, {client}, {dispositif} sont remplis
-- de façon déterministe : le LLM ne produit jamais le montant.
-- =============================================================================

INSERT INTO action_type (code, libelle, declencheur, gabarit, priorite_defaut) VALUES
 ('prevenir_client',
  'Prévenir le client',
  'toute mesure votée touchant le client',
  'Informer {client} de la modification du {dispositif} : {montant} € d''aide exposés, entrée en vigueur dans {delai} jours.',
  60),
 ('anticiper_depenses',
  'Avancer les dépenses éligibles',
  'baisse_taux ou baisse_plafond avec date d''effet future',
  'Étudier avec {client} l''engagement de dépenses {dispositif} avant l''entrée en vigueur ({delai} jours) : {montant} € en jeu.',
  80),
 ('etudier_reroutage',
  'Étudier un autre dispositif',
  'piste G3 fournie par P3',
  'Piste à étudier pour {client} : basculer une partie des dépenses du {dispositif} vers un autre dispositif ({montant} € en jeu).',
  50),
 ('mettre_a_jour_profil',
  'Compléter le profil client',
  'profil_complet = false',
  'Le profil de {client} est incomplet : impossible de chiffrer l''effet de la mesure {dispositif}. Compléter avant {delai} jours.',
  40),
 ('verifier_eligibilite',
  'Revérifier l''éligibilité',
  'modification des conditions (âge JEI, taille, seuil)',
  'Revérifier l''éligibilité de {client} au {dispositif} suite au changement des conditions (entrée en vigueur dans {delai} jours).',
  70)
ON CONFLICT (code) DO UPDATE
   SET libelle = EXCLUDED.libelle,
       declencheur = EXCLUDED.declencheur,
       gabarit = EXCLUDED.gabarit,
       priorite_defaut = EXCLUDED.priorite_defaut;
