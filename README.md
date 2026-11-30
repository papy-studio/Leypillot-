# Leypilot

Leypilot est une plateforme de veille réglementaire destinée aux consultants. Elle vise à suivre les textes officiels, détecter les évolutions du CIR, du CII et de la JEI, évaluer leur impact pour les clients et aider les consultants à prioriser leurs actions.

Le backend Python est organisé dans `leypilot/`. L'application React/PWA se trouve dans `web/`. Sur cette branche, le backend et les dossiers de plateforme sont encore en cours de construction ; le tableau de bord utilise des données de démonstration et ne constitue pas une analyse juridique ou fiscale.

## Démarrer l'interface

Prérequis : Node.js et npm.

```powershell
Set-Location .\web
npm install
npm run dev
```

Pour vérifier l'interface :

```powershell
npm run lint
npm run build
```

## Organisation du dépôt

```text
.
├── docs/
│   ├── adr/                  décisions d'architecture
│   └── conception/           conception et besoins
├── leypilot/
│   ├── commun/               socle partagé et modèles
│   │   ├── modeles/          modèles SQLAlchemy, un fichier par lot
│   │   └── llm/              intégration LLM partagée
│   ├── collecte/             collecte et détection (P1)
│   ├── mesure/               suivi des mesures (P2)
│   ├── calcul/               calcul des impacts (P3)
│   ├── alertes/              alertes et actions (P4)
│   ├── api/                  API FastAPI (P5)
│   └── taches/               tâches planifiées (P5)
├── migrations/               migrations de base de données (Alembic)
├── openfisca_leypilot/       paramètres et formules (P3)
├── web/                      interface React/PWA (P5)
├── donnees_exemple/          jeux de données de démonstration
└── tests/
    ├── unitaires/            tests par lot
    └── fil_rouge/            scénario de bout en bout
```

Les dossiers décrivent les responsabilités prévues ; leur présence ne signifie pas que tous les lots ou services sont déjà implémentés.

## Répartition des lots

| Lot | Responsabilité | Dossiers principaux |
|---|---|---|
| P1 | Collecter les textes et détecter les changements | `leypilot/collecte/` |
| P2 | Comprendre et suivre les mesures | `leypilot/mesure/`, `leypilot/commun/llm/` |
| P3 | Cibler les clients et calculer les impacts | `leypilot/calcul/`, `openfisca_leypilot/` |
| P4 | Alerter et proposer des actions | `leypilot/alertes/` |
| P5 | Socle, API, planification, interface et migrations | `leypilot/commun/`, `leypilot/api/`, `leypilot/taches/`, `web/`, `migrations/` |

Chaque lot est responsable de l'écriture de ses tables ; les autres lots les lisent via PostgreSQL.

## État du socle P5

La structure des paquets est en place, mais la configuration de déploiement et les services de plateforme restent à mettre en œuvre : base et migrations Alembic, planification des tâches, accès réseau aux sources officielles, gestion du secret PISTE et destinataires des alertes techniques. Aucun secret ne doit être ajouté au dépôt ; utiliser une configuration locale ignorée par Git ou un gestionnaire de secrets.
