# Leypilot

Leypilot est une plateforme de veille réglementaire pour les consultants. Elle suit les textes officiels (Journal officiel, Parlement, BOFiP), détecte les changements touchant le CIR, le CII et la JEI, chiffre leurs effets pour chaque client et aide les consultants à prioriser leurs actions.

## Ce que fait l'outil

1. Collecter les textes officiels et détecter les évolutions.
2. Comprendre et suivre les mesures, en citant les sources.
3. Cibler les clients concernés et chiffrer les impacts de façon déterministe.
4. Alerter les consultants et proposer des actions.
5. Enregistrer les décisions et leur historique.

Les données de l'interface sont des exemples de démonstration ; elles ne constituent pas une analyse juridique ou fiscale.

## Principes

Ces quatre principes s'imposent à tous les lots.

- **Le LLM ne produit jamais un montant.** Tous les montants viennent du moteur de calcul.
- **Pas de GPU.** Le LLM est appelé par API (Groq).
- **Pas d'e-mail.** Les alertes passent par l'application (notifications Web Push).
- **Sources officielles d'abord.** Chaque résumé cite le passage du texte dont il vient.

## Architecture

| Lot | Responsabilité | Fonctions du cahier technique | Dossiers |
|---|---|---|---|
| P1 | Collecter les textes et détecter les changements | S1, S2, A1 | `leypilot/collecte/` |
| P2 | Comprendre et suivre les mesures, couche LLM commune | S3, A2 à A5 | `leypilot/mesure/`, `leypilot/commun/llm/` |
| P3 | Cibler les clients et chiffrer les impacts | S4, M1 à M6, G3 | `leypilot/calcul/`, `openfisca_leypilot/` |
| P4 | Alerter et proposer des actions | S5, G1, G2, G4 | `leypilot/alertes/` |
| P5 | Socle, API, planification, interface et migrations | Socle transverse, G5, G6 | `leypilot/commun/`, `leypilot/api/`, `leypilot/taches/`, `web/`, `migrations/` |

Les données descendent en cascade : **P1 → P2 → P3 → P4 → P5**. Chaque lot lit seulement ce que produit le lot précédent et le transmet, enrichi, au suivant :

- P1 fournit à P2 les documents filtrés et les changements extraits ;
- P2 fournit à P3 les mesures : dispositif, paramètre, conditions, statut, date d'entrée en vigueur et résumé ;
- P3 fournit à P4 les impacts chiffrés : client concerné, aide exposée, écart, trace de calcul, piste à étudier ;
- P4 fournit à P5 les alertes, les actions et la liste de la semaine.

Deux outils communs restent hors de la cascade : la **plateforme** de P5 (machine virtuelle, base, planificateur, API) et la **couche LLM** de P2 (extraction de secours en S2, résumé S3, brouillon de règle M3, phrase d'action G4).

Le calcul repose sur un **moteur Python maison** (`leypilot/calcul/`) qui lit des paramètres YAML datés, avec leur référence Légifrance (`openfisca_leypilot/parametres/`). Ce choix est décrit dans l'ADR « Moteur de calcul » de P3 (`docs/adr/`).

### Une table, un propriétaire

Seul le lot propriétaire écrit dans sa table ; les autres la lisent via PostgreSQL. Toute évolution du schéma passe par P5, qui tient le schéma global, et par une migration Alembic.

| Lot | Tables |
|---|---|
| P1 | `document`, `cible`, `changement`, `execution_collecte` |
| P2 | `mesure`, `version_mesure`, `transition_mesure`, `resume`, `rattachement_a_valider`, `appel_llm` (cache de la couche LLM) |
| P3 | `client`, `impact`, `regle_proposee`, `calcul` |
| P4 | `parametres_consultant`, `alerte`, `lecture_alerte`, `avis_alerte`, `action`, `action_type` |
| P5 | `utilisateur`, `abonnement_push`, `journal_decision` |

```text
.
├── .github/workflows/       intégration continue
├── docs/                    conception et décisions d'architecture (ADR)
├── leypilot/
│   ├── commun/              configuration, base, modèles (P5)
│   │   ├── modeles/         tables SQLAlchemy, un fichier par lot (chaque lot)
│   │   └── llm/             couche LLM commune (P2)
│   ├── collecte/            collecte et détection (P1)
│   ├── mesure/              suivi des mesures (P2)
│   ├── calcul/              moteur de calcul des impacts (P3)
│   ├── alertes/             alertes et actions (P4)
│   ├── api/                 API FastAPI (P5)
│   └── taches/              tâches planifiées (P5)
├── migrations/              migrations Alembic (P5)
├── openfisca_leypilot/      paramètres YAML datés et cas tests (P3)
├── web/                     interface React/PWA (P5)
├── donnees_exemple/         jeux de données, dont le client B
└── tests/
    ├── unitaires/           un dossier par lot
    └── fil_rouge/           scénario client B de bout en bout
```

Le backend est dans `leypilot/` ; l'interface React/PWA est dans `web/`. Les dossiers indiquent les responsabilités du projet, mais tous les lots et services ne sont pas nécessairement déployables sur chaque branche.

## Fil rouge : le client B

Un même cas traverse les cinq lots et sert de test de bout en bout du MVP : le taux du CII passe de 30 % à 20 %, le client B a 400 000 € de dépenses éligibles, soit **400 000 € × (30 % − 20 %) = 40 000 € en jeu**, à six semaines de l'échéance. Chaque lot décrit ce que ce cas devient chez lui ; le scénario complet se trouve dans `tests/fil_rouge/`. C'est la vraie baisse de la loi de finances pour 2025 (dépenses exposées à compter du 1er janvier 2025) ; la démonstration, elle, part du taux en vigueur (20 %) et le ramène à 10 % (fictif), pour le même écart de 40 000 €.

## Démarrage

Prérequis : Git, Docker et Docker Compose. Python 3.12 et Node.js sont nécessaires pour le développement local.

Windows (PowerShell) :

```powershell
git clone https://github.com/papy-studio/Leypillot-.git
Set-Location .\Leypillot-
Copy-Item .env.example .env
docker compose up --build
```

macOS ou Linux :

```bash
git clone https://github.com/papy-studio/Leypillot-.git
cd Leypillot-
cp .env.example .env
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

Sous macOS ou Linux, activer l'environnement avec `source .venv/bin/activate`.

## Configuration et sécurité

Les paramètres locaux se configurent dans `.env`, qui n'est pas versionné. Ne jamais placer de secret PISTE ou de clé d'API dans le code ou dans le dépôt. Les accès réseau aux sources officielles et le routage des alertes techniques doivent être configurés pour l'environnement de déploiement.

Le LLM est fourni par **Groq** (API au format « chat completions » d'OpenAI), avec le modèle `openai/gpt-oss-120b`. Pour l'activer, renseigner dans `.env` :

```text
LLM_FOURNISSEUR=groq
LLM_MODELE=openai/gpt-oss-120b
LLM_CLE_API=<votre clé Groq>
```

Sans ces valeurs, l'application fonctionne sans LLM : les résumés sont produits par gabarit. L'usage d'un LLM externe sur des textes publics reste à faire valider par Leyton.

Les migrations Alembic sont appliquées au démarrage du conteneur API. Pour activer la collecte, configurer `COLLECTE_ACTIVE=true` et au moins une cible Sénat dans `SENAT_CIBLES` au format `session:texte` (ajouter `:commission` pour une cible en commission). La collecte est planifiée à 06:00, heure `Europe/Paris` par défaut ; `COLLECTE_BUDGET_EXAMEN=true` ajoute le passage de 19:00. Ces options sont désactivées par défaut et la collecte nécessite les modules du lot P1. Après chaque collecte, la chaîne de nuit suit la cascade, une tâche après l'autre (une tâche en échec n'arrête pas les suivantes) :

1. lot 2 : rattachement des changements aux mesures, statut, date d'entrée en vigueur et résumé (`python -m leypilot.taches.suivi_mesures`) ;
2. lot 3 : chiffrage de chaque mesure pour chaque client qui a déclaré le dispositif ; rien n'est recalculé quand rien n'a changé (`python -m leypilot.taches.chiffrage`) ;
3. lot 4 : alertes, actions proposées (G4, seulement pour une mesure votée, règle A5) et notifications urgentes, puis relances (`python -m leypilot.taches.generer_alertes generer`).

### Démonstration

Pour remplir une base neuve avec le portefeuille de démonstration (six clients fictifs chez `consultant1`, chacun suivi pour un seul produit Leyton : deux pour le CII dont le client B, deux pour le CIR, deux pour la JEI ; voir `donnees_exemple/demo_clients_leyton.json`), un amendement fictif qui ramène le taux du CII de 20 %, taux en vigueur, à 10 %, puis le texte adopté, chiffrage et alertes (client B : 80 000 € → 40 000 €), lancer une fois :

```bash
docker compose exec api python -m leypilot.taches.demo
```

La commande demande le mot de passe des trois comptes de démonstration (`consultant1@leypilot.demo` à `consultant3@leypilot.demo`) ; les six clients sont dans le portefeuille de `consultant1`. Avec `--sans-textes`, seuls les comptes et les clients sont chargés : c'est la base de départ de la démonstration avec le site source-demo. Les 24 clients du lot 3 (`donnees_exemple/lot3_clients_fictifs.json`) restent utilisés par les tests. Les documents sont marqués « fictif » et datés par rapport au jour du lancement (entrée en vigueur au 1er janvier suivant). Sans compte, le bouton « Voir la démo » de l'écran de connexion montre les maquettes validées, sans base.

Avant le premier démarrage, renseigner dans `.env` un `JWT_SECRET` aléatoire d'au moins 32 caractères (sinon la connexion est refusée) et, pour les notifications, les clés produites par `python -m leypilot.api.push cles`.

### Site source-demo : déposer un texte, voir l'alerte

`source_demo/` est un petit site qui joue le rôle d'une source réglementaire. On y dépose un texte de loi fictif (.txt, .md, .docx, .pdf ou .html) ; Leypilot le lit, comme un texte de l'Assemblée ou du Journal officiel, et la chaîne lots 2 → 4 s'enchaîne : mesure, chiffrage pour chaque client, alertes et actions.

```bash
uvicorn source_demo.app:app --port 8100                       # le site, ouvrir http://localhost:8100
SOURCE_DEMO_URL=http://localhost:8100 uvicorn leypilot.api.main:app --port 8000
```

Avec Docker : `docker compose --profile demo up` et `SOURCE_DEMO_URL=http://source-demo:8100` dans `.env`.

Fonctionnement :

- l'API relit `flux.json` toutes les `SOURCE_DEMO_INTERVALLE` secondes (5 par défaut) avec un en-tête `If-None-Match` : tant que rien n'est déposé, le site répond 304 et rien n'est fait. Un dépôt est lu en quelques secondes ;
- le flux n'est marqué comme lu qu'après l'enregistrement en base : un texte n'est jamais perdu. Après un échec, le flux est relu une minute plus tard ;
- au démarrage de l'API, la chaîne tourne une fois pour rattraper ce qu'un arrêt aurait interrompu ;
- un site injoignable est noté une seule fois dans la supervision (« source-demo (fictif) »), puis à nouveau quand il revient ;
- un document déposé deux fois (même numéro d'amendement) devient une nouvelle version : c'est ainsi qu'un amendement passe de « déposé » à « adopté ».

Un texte peut commencer par des lignes `Clé : valeur`, toutes facultatives : `Type` (amendement, texte adopté, loi, projet de loi), `Numéro`, `Sort` (adopté, rejeté…), `Date`, `Dossier`, `Titre`. Sans en-tête, le type est deviné à partir des premières lignes. Six exemples sont fournis dans `source_demo/exemples/`, à déposer dans l'ordre : l'amendement CII déposé (20 % → 10 %), le même adopté, le texte adopté, la loi publiée au JO, puis un amendement CIR (30 % → 25 %) et un amendement JEI (part de recherche 20 % → 25 %). Tous ces textes sont fictifs.

### Ajouter un client et tester son éligibilité

Dans « Clients », le bouton « Ajouter un client » ouvre un formulaire : effectif, chiffre d'affaires, bilan, date de création, dépenses de recherche et d'innovation, charges déductibles, régime d'imposition, détention du capital. « Tester l'éligibilité » donne, pour le CIR, le CII et la JEI, un statut (éligible, non éligible, à vérifier), chaque condition avec l'article qui la fonde et, pour le CIR et le CII, une estimation calculée par le moteur. « Ajouter au portefeuille » enregistre le client, ses déclarations pour les dispositifs qui ne sont pas exclus, puis chiffre pour lui les mesures déjà suivies.

Conditions vérifiées (CGI en vigueur) :

| Dispositif | Conditions |
|---|---|
| CIR (art. 244 quater B, I et II a à i) | entreprise industrielle, commerciale ou agricole imposée d'après son bénéfice réel ; dépenses de recherche. 30 % jusqu'à 100 M€, 5 % au-delà |
| CII (art. 244 quater B, II k) | PME au sens de l'annexe I du règlement (UE) n° 651/2014 ; même régime fiscal ; dépenses d'innovation exposées jusqu'au 31 décembre 2027. 20 %, plafond 400 000 € par an |
| JEI (art. 44 sexies-0 A) | 1° PME (moins de 250 personnes, et CA inférieur à 50 M€ ou bilan inférieur à 43 M€) ; 2° moins de 8 ans ; 3° recherche au moins 20 % des charges (voie a), ou entreprise universitaire (voie b), ou entre 5 et 20 % avec des indicateurs de performance fixés par décret (voie c) ; 4° capital détenu à 50 % au moins par des personnes physiques ou assimilées ; 5° création nouvelle |

C'est un premier tri : la nature des travaux, les voies b et c de la JEI, les taux outre-mer et Corse et le montant des exonérations JEI restent à confirmer par le consultant (rubrique « À confirmer avec le client » de chaque carte).

### Paramètres légaux (CIR, CII, JEI)

Le moteur lit ses taux, plafonds et conditions dans `openfisca_leypilot/parametres/` (`cir.yaml`, `cii.yaml`, `jei.yaml`), une valeur par date d'effet, chacune avec son lien Légifrance. Ces valeurs ont été relues dans toutes les versions des articles 244 quater B et 44 sexies-0 A du CGI (fonds LEGI de la DILA, celui que la collecte récupère chaque nuit). Chaque nuit, le chiffrage compare le YAML à la dernière version collectée et signale tout écart dans son bilan ; pour le vérifier à la main :

```bash
docker compose exec api python -m leypilot.calcul.loi            # articles en base
python -m leypilot.calcul.loi --archive LEGI_AAAAMMJJ-HHMMSS.tar.gz
```

Le moteur ne change jamais le YAML lui-même : un écart est corrigé par un humain. Pour la JEI, le moteur vérifie les conditions (âge, taille, part des dépenses de recherche) et garde l'aide déclarée par le client ; il ne recalcule pas les exonérations.

## État de la plateforme

La plateforme du lot 5 est décrite dans [docs/conception/lot5_plateforme.md](docs/conception/lot5_plateforme.md) : connexion des consultants (JWT), décision Accepter / Reporter / Rejeter et journal non modifiable, notifications Web Push, supervision de la collecte, interface React installable (PWA) issue du design validé. Alembic et le planificateur sont configurés. L'activation opérationnelle de la collecte dépend de l'intégration du lot P1 et de la configuration de ses cibles ; l'accès réseau sortant aux sources officielles et les destinataires des alertes techniques restent à confirmer pour l'environnement de déploiement.

## Contribuer

Lire [CONTRIBUTING.md](CONTRIBUTING.md) avant la première pull request. En bref : une branche par tâche, chacun ne modifie que ses dossiers, et toute modification de `leypilot/commun/` ou `migrations/` est relue par la personne 5.
