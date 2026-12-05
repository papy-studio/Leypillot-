# Lot 5 · Plateforme et interface (socle, G5, G6)

Fiche de la personne 5 : valeurs retenues pour chaque caractéristique de la répartition.
L'interface reprend le design validé par le groupe le 2 décembre 2026 (`web/`).

**Décision d'équipe :** il n'y a **qu'un rôle, consultant**. Pas de compte « expert » : c'est le
consultant qui valide les règles proposées par le lot 3.

| Caractéristique | Valeur retenue |
|---|---|
| Schéma global | Voir le tableau « Une table, un propriétaire » plus bas. Migrations Alembic (`migrations/`), appliquées au démarrage du conteneur. |
| Hébergement | Proposition : une machine virtuelle 2 vCPU, 4 Go, Docker Compose (PostgreSQL 16 + un conteneur API qui sert aussi l'interface). Sauvegarde quotidienne de la base (`pg_dump`), 30 jours. Fournisseur à valider par Leyton. |
| Validations Leyton | **Point ouvert** : hébergement, usage d'un LLM externe (Groq) sur des textes publics, durée de conservation du journal (proposition : 10 ans, durée de conservation des pièces comptables). |
| Planification | APScheduler dans le processus de l'API, fuseau `Europe/Paris`. Tâches : voir « Planification » plus bas. |
| API | Routes listées plus bas ; documentation interactive sur `/docs`. |
| Authentification | JWT HS256, durée 480 minutes (une journée de travail), secret de 32 caractères au moins sinon la connexion est refusée. Mots de passe hachés (scrypt salé), 12 caractères minimum. Comptes créés en ligne de commande (`python -m leypilot.api.comptes`), pas d'inscription libre. Un seul rôle : tous les écrans sont accessibles à tout consultant connecté. |
| Écrans | Connexion ; tableau de bord (liste de la semaine) ; veille réglementaire ; mesures et fiche mesure (règle à valider par le consultant) ; portefeuille et fiche client (actions proposées, décision) ; alertes et actions (centre de notifications, avis « utile ? ») ; historique (journal) ; paramètres (seuils, notifications, état des sources). |
| Maquettes | Le design validé est l'interface elle-même (`web/`), utilisable en démo sans serveur. |
| Web Push | Clés VAPID générées par `python -m leypilot.api.push cles`. Abonnement enregistré depuis l'écran Paramètres (`abonnement_push`). Notification urgente : « Alerte urgente : {client} » / « {montant} € en jeu, échéance dans {n} semaines. », ouvre le centre d'alertes. Un abonnement expiré est supprimé. Le lot 4 appelle `envoyer_notification(session, consultant_id, notification_urgente(...))`. |
| Décision G5 | Boutons Accepter / Reporter / Rejeter sur chaque action proposée. Motif obligatoire pour Reporter et Rejeter : liste proposée ou saisie libre (« Autre motif »). Reporter demande une date de rappel (dans les 12 mois) : l'action revient dans la liste du consultant à cette date (le lot 4 lit la dernière décision de l'action). |
| Journal G6 | Table `journal_decision` : consultant, action (id et libellé recopié), contexte (client, mesure, montant), décision, motif, date de rappel, horodatage. Un trigger refuse UPDATE, DELETE et TRUNCATE. Chaque consultant ne lit que ses propres décisions. |
| Prototype | React + TypeScript + Vite d'emblée (pas de Streamlit), installable en PWA. |
| Supervision | Les alertes techniques du lot 1 (`execution_collecte`) s'affichent dans Paramètres, carte « Sources de veille » : source en échec, écart de complétude, ou aucun passage depuis 36 heures. Journaux d'erreurs : sortie standard du conteneur (`docker compose logs api`). |
| Fil rouge client B | Notification « Alerte urgente : Nova Composites, 40 000 € en jeu, échéance dans 6 semaines » → centre d'alertes → fiche client (impact −40 000 €, actions proposées) → Accepter, Reporter ou Rejeter → la décision apparaît dans l'historique et ne peut plus être modifiée. |

## Routes de l'API

Toutes les routes sous `/api` demandent `Authorization: Bearer <jeton>`, sauf la connexion et la clé publique Web Push.

| Méthode et route | Entrée | Sortie |
|---|---|---|
| `POST /api/auth/connexion` | e-mail, mot de passe | jeton, durée, profil |
| `GET /api/moi` | — | profil (rôle : consultant) |
| `GET /api/mesures` | filtres `statut`, `dispositif` | mesures du lot 2 avec leur dernier résumé |
| `GET /api/mesures/{id}` | — | mesure, identifiants officiels, étapes du parcours |
| `GET /api/decisions/motifs` | — | motifs proposés pour Reporter et Rejeter |
| `POST /api/decisions` | action, décision, motif, date de rappel | ligne du journal créée |
| `GET /api/journal` | `limite` | décisions du consultant connecté |
| `GET /api/push/cle-publique` | — | clé VAPID publique |
| `POST /api/push/abonnements` | abonnement du navigateur | — |
| `POST /api/push/desabonnement` | endpoint | — |
| `GET /api/supervision/collecte` | — | état de chaque source |
| `GET /sante` | — | `{"statut": "ok"}` |

Les routes des alertes, actions et clients (lots 3 et 4) s'ajouteront dans `leypilot/api/` sur le même modèle.

## Planification

| Tâche | Lot | Horaire |
|---|---|---|
| Collecte des sources officielles | 1 | 06:00, et 19:00 pendant l'examen du budget |
| Traitement des nouveaux changements (mesures, résumés), entrées en vigueur, relance des résumés en attente | 2 | après la collecte (à brancher) |
| Chiffrage des mesures | 3 | après le lot 2 (à brancher) |
| Génération des alertes, relances, liste de la semaine | 4 | à brancher ; liste de la semaine le dimanche soir |

## Une table, un propriétaire

| Lot | Tables |
|---|---|
| 1 | `document`, `cible`, `changement`, `execution_collecte` |
| 2 | `mesure`, `transition_mesure`, `resume`, `rattachement_a_valider`, `version_mesure`, `appel_llm` |
| 3 | `client`, `impact`, `regle_proposee`, `calcul` |
| 4 | `parametres_consultant`, `alerte`, `lecture_alerte`, `avis_alerte`, `action`, `action_type` |
| 5 | `utilisateur`, `abonnement_push`, `journal_decision` |
