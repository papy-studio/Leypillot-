# Dictionnaire de données · profil client (lot 3, S4)

Propriétaire : P3. Lecteurs : P4 (ciblage, alertes), P5 (interface).
Modèles : `leypilot/commun/modeles/client.py`. Migration : `a3b1c2d3e4f5`.
Clients fictifs : `donnees_exemple/lot3_clients_fictifs.json` (24 clients, repris de ceux de P4 pour qu'on lise les mêmes données ; chargés par `leypilot.calcul.clients.charger_clients_fictifs`).

## Table `client`

| Colonne | Type | Obligatoire | Sens | Utilisé par |
|---|---|---|---|---|
| `id` | entier | oui | Identifiant interne | toutes les tables qui pointent vers un client |
| `code` | texte (20), unique | oui | Code lisible, ex. `CLI-B` | interface, clients fictifs |
| `consultant_id` | entier | oui | Consultant qui suit le client (clé vers `utilisateur.id` quand P5 aura la table) | P4 (RLS, alertes) |
| `raison_sociale` | texte (200) | oui | Nom de l'entreprise | interface |
| `siren` | texte (9), unique | non | Numéro SIREN | rapprochement |
| `taille` | texte : TPE, PME, ETI, GE | non | Taille déclarée | P4 (ciblage) |
| `effectif` | entier | non | Nombre de salariés | moteur : seuil PME (250) |
| `chiffre_affaires_eur` | montant | non | Chiffre d'affaires annuel | moteur : seuil PME (50 M€) |
| `total_bilan_eur` | montant | non | Total du bilan | moteur : seuil PME (43 M€) |
| `date_creation` | date | non | Date de création | JEI (âge < 8 ans) |
| `secteur_naf` | texte (6) | non | Code NAF, ex. `62.01Z` | ciblage |
| `cloture_exercice` | texte `MM-JJ` | oui, défaut `12-31` | Date de clôture de l'exercice | à utiliser quand l'exercice n'est pas l'année civile |
| `profil_complet` | booléen calculé par la base | — | Vrai si taille, effectif, chiffre d'affaires et date de création sont remplis | statut « profil incomplet » |
| `cree_le`, `mis_a_jour_le` | date et heure | oui | Horodatage | suivi |

## Table `client_dispositif`

Ce que le client a **déclaré** (donnée client, jamais un montant calculé). Clé : (`client_id`, `dispositif`, `annee`).

| Colonne | Type | Sens |
|---|---|---|
| `client_id` | entier, clé vers `client.id` | Le client |
| `dispositif` | texte : CIR, CII, JEI | Le dispositif déclaré |
| `annee` | entier | Année de la déclaration |
| `depenses_eligibles_eur` | montant | Dépenses déclarées (pour le CII : dépenses d'innovation) |
| `taux_applique` | décimal (5,4) | Taux appliqué dans la déclaration |
| `aide_declaree_eur` | montant | Aide déclarée : « aide exposée » de la phase 1 (P4) |

## Passage vers le moteur

`entrees_client(session, client, "CII")` donne au moteur : `effectif`, `chiffre_affaires`, `total_bilan`, `date_creation` et `depenses_innovation` (dépenses de la **dernière année déclarée**).

## Hypothèses à faire confirmer par Leyton

- Les dépenses de la dernière année déclarée servent pour l'exercice chiffré.
- L'exercice est l'année civile (la colonne `cloture_exercice` permettra de faire autrement).
- La définition PME ignore les liens avec d'autres sociétés.

## À régler avec P4

P4 a écrit sa propre table `client` dans `donnees_exemple/01_schema_lot4.sql`. La table de référence est celle-ci (même colonnes) : le lot 4 lit `client` et `client_dispositif` sans les recréer.
