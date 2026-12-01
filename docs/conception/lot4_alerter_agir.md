# Lot 4 · Alerter et agir (S5, G1, G2, G4) — fiche de conception

**Mission** : faire arriver la bonne alerte au bon consultant, au bon niveau d'urgence, avec une action classée.

**Reçoit** de P2 les mesures (phase 1) et de P3 les impacts chiffrés (phase 2).
**Fournit** à P5 les alertes (ids à pousser en Web Push), les actions et la liste de la semaine.

## Contrat d'entrée (phase 1) — mesures de P2

Fichier JSON (en attendant la table `mesure` écrite par P2) : `{"version_contrat": "1", "mesures": [...]}`.

| Champ | Type | Obligatoire | Remarque |
|---|---|---|---|
| `id` | texte | oui | identifiant stable : clé de regroupement des alertes |
| `dispositif` | `CIR` \| `CII` \| `JEI` | oui | |
| `parametre` | texte | oui | ex. `taux`, `plafond_depenses`, `age_maximal` |
| `ancienne_valeur` / `nouvelle_valeur` | nombre ou texte | non | `"30 %"`, `0.3`, `400000`, `null` = paramètre créé ou abrogé |
| `statut` | texte | oui | statuts de la machine à états de P2 (voir `seuil.POIDS_STATUT`) |
| `date_entree_vigueur` | date ISO | non | |
| `date_certaine` | booléen | non | |
| `resume` | texte | non | résumé vérifié de P2, repris tel quel |
| `a_verifier` | booléen | non | affiché « à vérifier » dans le titre |

Exemple : `donnees_exemple/mesures_exemple.json`. Une mesure invalide est ignorée et journalisée, sans bloquer les autres.

## Caractéristiques et valeurs retenues

| Caractéristique | Valeur retenue |
|---|---|
| **Score d'importance** (phase 1) | `100 × (0,35·statut + 0,25·ampleur + 0,25·exposition + 0,15·proximité)`. Statut : de 0,20 (déposée) à 1 (publiée au JO). Ampleur : variation relative de la valeur, plafonnée à 1 (30 %→20 % = 0,33) ; 1 si paramètre créé ou abrogé, 0,5 si texte non chiffrable. Exposition : aide exposée du portefeuille ÷ montant de référence du consultant (plafonné à 1). Proximité : 1 − jours/180 (0,3 si date inconnue). Le détail est stocké dans `alerte.detail_score`. |
| **Filtre** | Nouvelle alerte si `score ≥ seuil_score` (réglable, défaut **40**). Une alerte déjà ouverte est toujours mise à jour. |
| **Seuil d'urgence** | Unité : euros d'aide exposée **par client** (aide déclarée, pas un montant LLM). Défaut **50 000 €**, avec un délai de **60 jours** avant entrée en vigueur. Urgent = texte voté ET un client ≥ seuil ET entrée en vigueur ≤ délai. Réglable : `PATCH /alertes/parametres`. |
| **Volume** | `max_alertes_par_jour` (défaut : pas de plafond). Coupe les nouvelles alertes « information » les moins bien notées ; jamais les urgentes ni les mises à jour. |
| **Dispositifs suivis** | Défaut CIR, CII, JEI. Option `inclure_sans_client` (défaut non) pour suivre aussi les mesures sans client concerné. |
| **Regroupement** | Clé `(consultant, mesure, phase)` (contrainte `uq_alerte_regroupement`). Une nouvelle étape (statut, date ou valeur changés) incrémente `version` et remet les relances à zéro ; sans changement, aucune notification. Mesure abandonnée/censurée : l'alerte existante est close en « information ». |
| **Relance** | Alerte urgente dont la version courante n'est pas lue : relance après **24 h**, au plus **2** fois (réglable). Commande `relancer`. |
| **Avis du consultant** | Utile / Pas utile. Motifs : déjà connu, client non concerné, montant trop faible, trop tôt, information erronée, autre. Motif obligatoire si « Pas utile ». Indicateur : part d'alertes utiles = utiles ÷ alertes ayant reçu un avis. |
| **Row-Level Security** | `SET LOCAL app.consultant_id` / `app.role` en début de transaction (rôle `leypilot_app`). Politiques sur `client`, `client_dispositif`, `alerte`, `lecture_alerte`, `avis_alerte`, `action`, `parametres_consultant`, et `impact` (si la table de P3 existe). L'expert voit tout en lecture. La tâche planifiée utilise `leypilot_batch` (BYPASSRLS). Preuve : `donnees_exemple/test_rls_lot4.sql`. |
| **Contrainte A5** | Trigger `trg_action_mesure_votee` : refuse une `action` si la mesure n'est pas `votee_definitivement`, `promulguee`, `publiee_jo` ou `en_vigueur`. |
| **Notification** | Ids des alertes transmis à P5 (`leypilot.api.notifications.envoyer_push_alertes`). Pas d'e-mail. |
| **Fil rouge client B** | Mesure `MES-PLF2027-CII-TAUX`, votée, à J−42. Consultant 1 : alerte **urgente**, score ≈ 71, B cité avec 120 000 € d'aide exposée. Les autres consultants ne voient pas B. Les 40 000 € viennent de P3 en phase 2 (`ecart_eur`). |

## Points ouverts

- **Base du seuil** (à confirmer) : l'« aide exposée » = dernière aide déclarée par dispositif (`client_dispositif.aide_declaree_eur`). Retenu pour la phase 1.
- **Début d'Agir** (à trancher avec P3) : proposition = actions possibles dès le vote définitif (A5), avec « chiffrage en attente » tant que P3 n'a pas chiffré.
- **Valeurs Leyton** : seuil 50 000 €, délai 60 j, seuil de score 40 = valeurs provisoires à faire valider (section 11 du cahier des charges).
- **Propriété de `client`** : la répartition la donne à P3. Le schéma est proposé ici ; il faut le valider avec P3 (dictionnaire de données) et P5 (Alembic).
- **Statuts de P2** : la liste de `POIDS_STATUT` est à aligner sur la machine à états définitive.
- **Exposition en phase 1** : on compte tous les clients du dispositif ; le ciblage fin (seuils, taille, période) revient à P3 en phase 2.

## Phase 2 (à faire)

Alertes `phase = 'impact'` à partir de la table `impact` de P3 (écart en €), score de priorité des actions, liste du dimanche (Jinja2), catalogue `action_type` (amorcé dans `03_action_types.sql`) et phrase G4 via la couche LLM de P2, avec les montants insérés par gabarit.

## Lancer

```bash
# base de test
psql -d leypilot -f donnees_exemple/01_schema_lot4.sql
python -m leypilot.taches.generer_clients_fictifs          # -> donnees_exemple/clients_fictifs.(sql|json)
psql -d leypilot -f donnees_exemple/clients_fictifs.sql
psql -d leypilot -f donnees_exemple/03_action_types.sql
psql -d leypilot -f donnees_exemple/02_rls_lot4.sql
psql -d leypilot -f donnees_exemple/test_rls_lot4.sql       # preuve d'isolement + A5

# alertes sans base (démo)
python -m leypilot.taches.generer_alertes generer --sans-base \
    --mesures donnees_exemple/mesures_exemple.json \
    --clients donnees_exemple/clients_fictifs.json --date 2026-11-28

# alertes avec base
export LEYPILOT_DATABASE_URL=postgresql+psycopg://leypilot_batch@localhost/leypilot
python -m leypilot.taches.generer_alertes generer --mesures donnees_exemple/mesures_exemple.json --synchroniser-mesures
python -m leypilot.taches.generer_alertes relancer

# tests
python -m pytest tests/unitaires/alertes tests/fil_rouge
```

Dépendances : `pydantic>=2`, `sqlalchemy>=2`, `psycopg[binary]>=3`, `fastapi` (routes), `pytest`.
