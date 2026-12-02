# test-demo-design-Leypilot

Maquettes cliquables de Leypilot, le copilote de veille réglementaire (projet Leyton CognitX).
React + TypeScript + Vite. Toutes les données sont fictives (clients et textes inventés pour la démo).

**Statut :** design validé par le groupe le 2 décembre 2026. C'est la référence visuelle de l'interface : l'application `web/` (personne 5) le reprend écran par écran.

## Lancer la démo

```bash
npm install
npm run dev
```

Puis ouvrir l’adresse affichée (en général http://localhost:5173).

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

- `src/data.ts` : toutes les données fictives
- `src/index.css` : couleurs, typographie, grilles
- `src/components/ui.tsx` : cartes, jauge, pastilles, parcours du texte
- `src/pages/` : une page par fichier
