# Leypilot

Leypilot est une plateforme de veille réglementaire pour les consultants. Elle suit les textes officiels, détecte les changements touchant le CIR, le CII et la JEI, évalue leurs effets pour les clients et aide les consultants à prioriser leurs actions.

## Ce que fait l'outil

1. Collecter les textes officiels et détecter les évolutions.
2. Comprendre et suivre les mesures, en citant les sources.
3. Cibler les clients concernés et calculer les impacts de façon déterministe.
4. Alerter les consultants et proposer des actions.
5. Enregistrer les décisions et leur historique.

Les données de l'interface sont des exemples de démonstration ; elles ne constituent pas une analyse juridique ou fiscale.

## Modèle d'IA (prototype)

- Fournisseur **Groq** (API au format « chat completions » d'OpenAI), modèle `openai/gpt-oss-120b`, offre gratuite.
- Réglage dans le `.env` de chacun, jamais commité : `LLM_FOURNISSEUR=groq`, `LLM_MODELE=openai/gpt-oss-120b`, `LLM_CLE_API=<sa clé>`.
- Le client est dans `leypilot/commun/llm/client.py` (`ClientFournisseur`). Sans ces lignes, tout fonctionne sans LLM.

## Architecture

| Lot | Responsabilité | Dossiers |
|---|---|---|
| P1 | Collecter les textes et détecter les changements | `leypilot/collecte/` |
| P2 | Comprendre et suivre les mesures | `leypilot/mesure/`, `leypilot/commun/llm/` |
| P3 | Cibler les clients et calculer les impacts | `leypilot/calcul/`, `openfisca_leypilot/` |
| P4 | Alerter et proposer des actions | `leypilot/alertes/` |
| P5 | Socle, API, planification, interface et migrations | `leypilot/commun/`, `leypilot/api/`, `leypilot/taches/`, `web/`, `migrations/` |

Chaque lot est responsable de l'écriture de ses tables ; les autres lots les lisent via PostgreSQL.

```text
.
├── .github/workflows/       intégration continue
├── docs/                    conception et décisions d'architecture
├── leypilot/
│   ├── commun/              configuration, base, modèles et intégration LLM
│   ├── collecte/            collecte et détection (P1)
│   ├── mesure/              suivi des mesures (P2)
│   ├── calcul/              calcul des impacts (P3)
│   ├── alertes/             alertes et actions (P4)
│   ├── api/                 API FastAPI (P5)
│   └── taches/              tâches planifiées (P5)
├── migrations/              migrations Alembic (P5)
├── openfisca_leypilot/      calculs et paramètres (P3)
├── web/                     interface React/PWA (P5)
├── donnees_exemple/         jeux de données
└── tests/                   tests unitaires et fil rouge
```

Le backend est dans `leypilot/` ; l'interface React/PWA est dans `web/`. Les dossiers indiquent les responsabilités du projet, mais tous les lots et services ne sont pas nécessairement déployables sur chaque branche.

## Démarrage

Prérequis : Git, Docker et Docker Compose. Python 3.12 et Node.js sont nécessaires pour le développement local.

```powershell
git clone https://github.com/papy-studio/Leypillot-.git
Set-Location .\Leypillot-
Copy-Item .env.example .env
docker compose up --build
```

L'application (interface et API) répond sur `http://localhost:8000`, la documentation de l'API sur `http://localhost:8000/docs`.

Il n'y a qu'un rôle, **consultant**, et pas d'inscription libre. Créer un compte :

```powershell
docker compose exec api python -m leypilot.api.comptes creer --email prenom.nom@exemple.fr --nom "Prénom Nom"
```

Sans compte, le bouton « Voir la démo » de l'écran de connexion ouvre l'interface avec des données fictives.

Pour développer l'interface séparément (elle appelle l'API sur le port 8000) :

```powershell
Set-Location .\web
npm install
npm run dev
```

Pour installer les dépendances Python et lancer les vérifications :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
ruff check .
pytest
```

## Configuration et sécurité

Les paramètres locaux se configurent dans `.env`, qui n'est pas versionné. Ne jamais placer de secret PISTE ou de clé d'API dans le code ou dans le dépôt. Les accès réseau aux sources officielles et le routage des alertes techniques doivent être configurés pour l'environnement de déploiement.

Les migrations Alembic sont appliquées au démarrage du conteneur API. Pour activer la collecte, configurer `COLLECTE_ACTIVE=true` et au moins une cible Sénat dans `SENAT_CIBLES` au format `session:texte` (ajouter `:commission` pour une cible en commission). La collecte est planifiée à 06:00, heure `Europe/Paris` par défaut ; `COLLECTE_BUDGET_EXAMEN=true` ajoute le passage de 19:00. Ces options sont désactivées par défaut et la collecte nécessite les modules du lot P1.

Avant le premier démarrage, renseigner dans `.env` un `JWT_SECRET` aléatoire d'au moins 32 caractères (sinon la connexion est refusée) et, pour les notifications, les clés produites par `python -m leypilot.api.push cles`.

## État de la plateforme

La plateforme du lot 5 est décrite dans [docs/conception/lot5_plateforme.md](docs/conception/lot5_plateforme.md) : connexion des consultants (JWT), décision Accepter / Reporter / Rejeter et journal non modifiable, notifications Web Push, supervision de la collecte, interface React installable (PWA) issue du design validé. Alembic et le planificateur sont configurés. L'activation opérationnelle de la collecte dépend de l'intégration du lot P1 et de la configuration de ses cibles ; l'accès réseau sortant aux sources officielles et les destinataires des alertes techniques restent à confirmer pour l'environnement de déploiement.
