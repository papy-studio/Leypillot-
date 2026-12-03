# Leypilot · interface (lot 5)

Interface de Leypilot, le copilote de veille réglementaire (projet Leyton CognitX), issue du design « test-demo-design ».
React + TypeScript + Vite, installable en PWA.

**Statut :** design validé par le groupe le 2 décembre 2026.

Deux modes, au choix sur l'écran de connexion :

- **connecté** : compte consultant (seul rôle de la plateforme), données réelles lues dans l'API (mesures, décisions et journal, notifications, état des sources) ;
- **démo** : données fictives (clients et textes inventés), rien n'est envoyé au serveur.

Les écrans qui dépendent des lots 3 et 4 (clients, impacts chiffrés, alertes) affichent encore les données fictives.

## Lancer la démo

```bash
npm install
npm run dev
```

Puis ouvrir l’adresse affichée (en général http://localhost:5173). Les appels à `/api` sont redirigés vers l’API sur le port 8000 (voir le README à la racine). En production, l’API sert l’interface compilée (`npm run build`).

## Pages

| Page | Adresse | Rôle |
| --- | --- | --- |
| Tableau de bord | `#/` | Reprise du layout de référence : montant en jeu, alertes urgentes, clients les plus touchés, courbe sur 12 mois |
| Veille réglementaire | `#/veille` | Textes détectés, filtres par dispositif, étape de chaque texte (Anticiper) |
| Mesures | `#/mesures` | Une carte par mesure, état du chiffrage |
| Fiche mesure | `#/mesures/cii-2027` | Résumé par l’IA, règle de calcul à valider, clients touchés (Mesurer) |
| Portefeuille | `#/clients` | Liste des clients triable, montant en jeu, priorité |
| Fiche client | `#/clients/nova` | Client B : impact chiffré, actions proposées, autre option (Agir) |
| Alertes et actions | `#/alertes` | Alertes triées par montant et délai, retour « alerte utile ? » |
| Historique | `#/historique` | Journal de ce que Leypilot a détecté et de ce que le consultant a décidé |
| Paramètres | `#/parametres` | Seuils d’urgence, dispositifs suivis, canaux (pas d’e-mail), sources |

## Repères de design

- Layout : cadre gris, coque crème arrondie, barre latérale blanche, cartes blanches sans ombre (maquette de référence).
- Couleurs : texte en bleu marine Leyton `#012D48`, accents ambre `#F2C46D`, orange Leyton `#EE6739` réservé à l’urgence.
- Police : Manrope (embarquée, fonctionne hors ligne).
- Élément signature : le parcours du texte (Proposée → Votée → Publiée → Appliquée), présent sur la veille, les mesures, la fiche client et les alertes.
- La carte « Autre option » de la fiche client est la seule carte foncée : c’est l’idée qui rapporte au client.

## Où modifier

- `src/api.ts` : appels à l’API ; `src/session.tsx` : connexion et mode démo
- `src/components/DecisionPanel.tsx` : décision Accepter / Reporter / Rejeter (G5)
- `public/service-worker.js` : PWA et notifications Web Push ; `src/push.ts` : abonnement

- `src/data.ts` : toutes les données fictives
- `src/index.css` : couleurs, typographie, grilles
- `src/components/ui.tsx` : cartes, jauge, pastilles, parcours du texte
- `src/pages/` : une page par fichier
