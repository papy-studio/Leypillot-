# ADR 0003 · Source-demo : Leypilot relit le site toutes les 5 secondes

- **Date :** 2026-12-07
- **Statut :** proposée
- **Auteur :** à compléter

## Contexte

Pour la démonstration, l'équipe veut un site à elle, `source-demo`, où l'on dépose un texte de loi fictif (amendement, texte adopté, loi). Leypilot doit le lire « exactement comme une source réglementaire » et réagir en direct, devant le public : mesure, chiffrage, alertes, actions.

Contraintes :

- **délai court** : le public doit voir l'effet d'un dépôt en quelques secondes, pas le lendemain (la collecte réelle tourne à 06:00) ;
- **même chemin que les vraies sources** : connecteur, dépôt des documents, versions, puis lots 2 → 4. Une démo qui passe par un raccourci ne prouve rien ;
- **aucun texte perdu** si l'API s'arrête ou si la base refuse un enregistrement ;
- **le site doit rester simple** (« juste une case où on upload le document ») et l'équipe doit pouvoir l'arrêter, le relancer ou le couper du réseau sans casser Leypilot ;
- **rien de nouveau à installer** : FastAPI, httpx et APScheduler sont déjà dans le projet.

## Décision

Le site publie un index, `flux.json`, avec un ETag (empreinte de l'index). Dans l'API, une tâche APScheduler relit cet index toutes les `SOURCE_DEMO_INTERVALLE` secondes (5 par défaut) avec `If-None-Match`.

- **Rien de neuf** : le site répond 304, sans corps. Rien n'est fait.
- **Index changé** : le connecteur `DEMO` lit les documents et les passe à `executer_connecteur`, comme une source officielle. Ensuite la chaîne de nuit (suivi des mesures, chiffrage, alertes) s'enchaîne aussitôt.
- **Fiabilité** :
  - l'ETag n'est retenu qu'après l'enregistrement en base : en cas d'échec, l'index est relu, une minute plus tard ;
  - au démarrage de l'API, la chaîne tourne une fois pour rattraper ce qu'un arrêt aurait interrompu ;
  - un même document déposé deux fois (même numéro d'amendement) donne une nouvelle version, et seul le dernier dépôt compte ;
  - une seule exécution à la fois (`max_instances=1`, `coalesce`) ;
  - une panne du site est notée une fois dans la supervision, puis à son retour.
- **Activation** : la surveillance ne démarre que si `SOURCE_DEMO_URL` est renseignée. Le site tourne à part (port 8100, service Docker du profil `demo`).

Mesuré sur PostgreSQL le 7 décembre 2026 : une loi déposée passe la mesure à « publiée au JO » en 1,3 s, et la chaîne complète tourne en moins de 6 s.

## Alternatives étudiées

| | A. Relecture avec ETag (retenue) | B. Le site prévient l'API (webhook) | C. Connexion ouverte (SSE ou WebSocket) | D. Dépôt directement dans Leypilot |
|---|---|---|---|---|
| Délai | 0 à 5 s | immédiat | immédiat | immédiat |
| Même chemin qu'une vraie source | oui : Leypilot va chercher | non : la source pousse | en partie | non : aucun connecteur |
| Texte perdu si l'API est arrêtée | non, relu au redémarrage | oui, sans file d'attente ni nouvel essai | oui, sans reprise à écrire | non |
| Complexité | faible | moyenne : secret partagé, nouvel essai | moyenne : reconnexion, état côté site | faible |
| Coût | 17 280 requêtes par jour, 304 sans corps | quasi nul | une connexion ouverte | nul |

- **B. Webhook** : le plus rapide, mais le site devient responsable de la livraison. Il faut une route publique protégée par un secret, et rejouer les envois quand l'API est arrêtée. Surtout, aucune source officielle (DILA, Assemblée, Sénat) ne prévient Leypilot : la démo montrerait un fonctionnement qui n'existe pas.
- **C. SSE ou WebSocket** : temps réel sans relecture, mais il faut gérer les coupures et la reprise au bon endroit. C'est trop de mécanique pour gagner moins de 5 secondes.
- **D. Téléverser dans Leypilot** : le plus simple, mais la démo ne montrerait plus la collecte. C'est précisément ce que l'équipe veut prouver.
- **Garder la collecte de 06:00** : rien à écrire, mais inutilisable devant un public.

## Conséquences

- **Plus facile** : la démo suit le chemin réel (connecteur, versions, rattachement, chiffrage, alertes). Un bug de collecte se voit donc en démo : deux requêtes qui échouaient sur PostgreSQL ont été trouvées ainsi. Le site peut être arrêté ou relancé à tout moment.
- **Plus difficile** : jusqu'à 5 s d'attente, à annoncer pendant la démo ou à réduire avec `SOURCE_DEMO_INTERVALLE`. L'API fait une requête toutes les 5 s tant que la variable est renseignée : elle doit rester vide hors démonstration.
- **Données** : la source `DEMO` est enregistrée comme les autres (sans migration, enum stockée en texte). Les documents portent `meta.fictif = true` et apparaissent comme « source-demo (fictif) ». Une base qui a servi à une démo contient donc des mesures fictives : utiliser une base dédiée.
- **Ne s'applique pas aux sources officielles** : la collecte réelle reste planifiée (06:00, et 19:00 en période budgétaire). Une relecture fréquente des sources officielles demanderait une autre ADR (quotas, conditions d'usage).
- **À revoir** si la démo doit réagir instantanément : passer à l'option C, côté site uniquement, en gardant la relecture comme filet de sécurité.
