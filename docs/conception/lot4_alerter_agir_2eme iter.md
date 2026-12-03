# Lot 4 · Alerter et agir (S5, G1, G2, G4) — fiche de conception

**Mission** : faire arriver la bonne alerte au bon consultant, au bon niveau d'urgence, avec une action classée.

**Lit** (jamais d'écriture) : `mesure` (lot 2, id entier), `impact` et `client` (lot 3), `journal_decision` (lot 5).
**Écrit** : `parametres_consultant`, `alerte`, `lecture_alerte`, `avis_alerte`, `action_type`, `action`.
**Fournit** à P5 : l'API `/api/alertes` et l'envoi des notifications urgentes (`leypilot/api/push.py`).

Un seul rôle : le **consultant**. Pas de rôle expert.

## Où est quoi

| Élément | Fichier |
|---|---|
| Modèles SQLAlchemy des 6 tables | `leypilot/commun/modeles/alertes.py` |
| Migration Alembic (tables, triggers, RLS, rôles, catalogue d'actions) | `migrations/versions/20261203_lot4_alertes.py` |
| Noms de colonnes lus chez les autres lots (un seul endroit à ajuster) | `leypilot/alertes/sources.py` |
| Score, urgence | `leypilot/alertes/seuil.py` |
| Génération des alertes (regroupement, seuil, plafond) | `leypilot/alertes/generateur.py` |
| Accès base (lecture mesure/impact, alertes, actions/journal) | `leypilot/alertes/depot.py` |
| Relances, part d'alertes utiles | `leypilot/alertes/suivi.py` |
| Notifications Web Push (appel à P5) | `leypilot/alertes/notifier.py` |
| Tâche planifiée `generer` / `relancer` | `leypilot/taches/generer_alertes.py` |
| Routes | `leypilot/api/routes_alertes.py` |

## Entrées

- **Mesures** : table `mesure` du lot 2 (dispositif, paramètre, ancienne/nouvelle valeur, statut, date d'entrée en vigueur, résumé).
- **Montants** : table `impact` du lot 3, une ligne par (mesure, client) : `aide_exposee`, `ecart`, `statut_chiffrage`. Le consultant d'un impact est celui de `client.consultant_id`. Aucun montant ne vient d'un LLM.

Une mesure sans aucun impact de P3 pour un consultant ne lui génère pas d'alerte (sauf option `inclure_sans_client`).

## Valeurs retenues

| Caractéristique | Valeur retenue |
|---|---|
| **Score d'importance** | `100 × (0,35·statut + 0,25·ampleur + 0,25·exposition + 0,15·proximité)`. Statut : 0,20 (déposée) à 1 (publiée au JO). Ampleur : variation relative, plafonnée à 1 ; 1 si paramètre créé/abrogé ; 0,5 si texte non chiffrable. Exposition : somme des `aide_exposee` du consultant sur la mesure ÷ montant de référence (100 000 € par défaut). Proximité : 1 − jours/180 (0,3 si date inconnue). Détail stocké dans `alerte.detail_score`. |
| **Filtre** | Nouvelle alerte si `score ≥ seuil_score` (réglable, défaut **40**). Une alerte déjà ouverte est toujours mise à jour. |
| **Urgence** | Urgent = texte voté ET un client avec `aide_exposee ≥ seuil_urgence_eur` (défaut **50 000 €**) ET entrée en vigueur ≤ `delai_urgence_jours` (défaut **60**). Réglable : `PATCH /api/alertes/parametres`. |
| **Volume** | `max_alertes_par_jour` (défaut : aucun plafond). Coupe les nouvelles alertes « information » les moins bien notées ; jamais les urgentes ni les mises à jour. |
| **Regroupement** | Clé `(consultant, mesure, phase)`. Une alerte est mise à jour (version + 1, relances remises à zéro) quand la mesure change d'étape **ou que P3 modifie le chiffrage** ; sinon rien n'est émis. Mesure abandonnée/censurée : l'alerte existante est close en « information ». |
| **Relance** | Alerte urgente non lue : après **24 h**, **2** fois au plus (réglable). |
| **Avis** | Utile / Pas utile ; motif obligatoire si « Pas utile ». |
| **Notification** | Seules les alertes **urgentes** (nouvelles, mises à jour, relances) : `envoyer_notification(session, consultant_id, notification_urgente(client, montant, semaines, alerte_id))`. Client = le plus touché ; montant = **l'écart chiffré par P3** (sinon l'aide exposée) ; semaines = jours ÷ 7. Si `leypilot.api.push` est introuvable, une erreur est levée (pas d'échec silencieux). |
| **RLS** | `leypilot_app` ne voit que `client.consultant_id = app.consultant_id` (client, impact, alerte, lecture_alerte, avis_alerte, action, parametres_consultant). Le contexte est posé par `ouvrir_contexte_consultant` à chaque requête. `leypilot_batch` (tâches) contourne la RLS. **Aucun rôle expert.** |
| **A5** | Trigger `trg_action_mesure_votee` : refuse une `action` si la mesure n'est pas `votee_definitivement`, `promulguee`, `publiee_jo` ou `en_vigueur`. |
| **Actions et décisions** | `action` n'a pas de colonne statut. La décision (Accepter / Reporter / Rejeter) est dans `journal_decision` (lot 5, avec `action_id`). `GET /api/alertes/actions` renvoie les actions jamais décidées et celles dont la **dernière** décision est « Reporter » avec `reporter_au` échu. |
| **Fil rouge client B** | Mesure CII votée à J−42. Consultant de B : alerte **urgente**, score ≈ 71, B cité avec 120 000 € d'aide exposée et **40 000 € en jeu** (écart de P3). Notification : « Client B · 40 000 € · 6 semaines ». Les autres consultants ne voient pas B. |

## Hypothèses à confirmer avec les autres lots

- **Lot 2 (`mesure`)** : id entier ; colonnes `dispositif, parametre, ancienne_valeur, nouvelle_valeur, statut, date_entree_vigueur, resume` ; liste des statuts (A5 et `seuil.POIDS_STATUT`).
- **Lot 3 (`impact`, `client`)** : `impact(mesure_id, client_id, aide_exposee, ecart, statut_chiffrage)` avec une ligne par (mesure, client) ; `client(id, consultant_id, raison_sociale)` ; valeur `profil_incomplet` pour `statut_chiffrage`.
- **Lot 5** : `journal_decision(id, action_id, decision, reporter_au, decide_le)` avec la valeur `reporter` ; `ConsultantDep` fournit le consultant (objet avec `.id`) ; `SessionDep` fournit une session SQLAlchemy ; `leypilot.commun.modeles.base.Base` existe ; signature exacte de `notification_urgente`.
- Tous les identifiants (`utilisateur.id`, `client.id`, `mesure.id`) sont des entiers.

Si un nom diffère : changer la valeur dans `leypilot/alertes/sources.py` (colonnes) ; l'import de `Base` dans le modèle ; ou `notifier.py` (appel push).

## Points ouverts

- Valeurs par défaut (40 ; 50 000 € ; 60 jours) provisoires : à valider par Leyton.
- Début d'« Agir » (à trancher avec P3) : actions possibles dès le vote définitif (A5).
- Phase 2 (à faire) : alertes `phase = 'impact'`, score de priorité des actions, génération des actions, liste du dimanche, phrase G4.

## Brancher et lancer

```python
# leypilot/api/main.py
from leypilot.api.routes_alertes import router as router_alertes
app.include_router(router_alertes)        # le préfixe /api/alertes est dans le routeur
```

```bash
# migration : renseigner down_revision et depends_on dans le fichier, puis
alembic upgrade head

# tâches planifiées (à déclarer dans le planificateur de P5)
export LEYPILOT_DATABASE_URL=postgresql+psycopg://leypilot_batch@localhost/leypilot
python -m leypilot.taches.generer_alertes generer
python -m leypilot.taches.generer_alertes relancer

# tests
python -m pytest tests/unitaires/alertes tests/fil_rouge
# base de test : tests/sql/stubs_autres_lots.sql (imite les lots 2, 3, 5), migration, donnees_test.sql, puis
psql -d <base_de_test> -v ON_ERROR_STOP=1 -f tests/sql/test_rls_lot4.sql
```
