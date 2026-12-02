# Lot 1 · Collecter et détecter (personne 1)

Récupère chaque jour les textes officiels, garde ceux qui touchent le CIR, le CII ou la JEI, prouve qu'il n'en manque aucun (A1), et en extrait les **changements** (S2) : quel article, quelle valeur avant, quelle valeur après, avec le passage exact qui le prouve. Le lot 1 n'alimente que le lot 2 (cascade P1 → P2 → P3 → P4 → P5).

## Utilisation

Tâche de nuit (appelée par le planificateur de P5) :

```python
from datetime import date, timedelta
from leypilot.collecte.depot import charger_cibles, pour_lot2
from leypilot.collecte.sources.jorf import ConnecteurJORF
from leypilot.collecte.tache_nuit import executer_connecteur

charger_cibles(session)  # premier démarrage seulement : remplit la table cible
for connecteur in (ConnecteurJORF(dossier_brut), ...):
    executer_connecteur(session, connecteur, depuis=date.today() - timedelta(days=1))
session.commit()  # le lot 1 ne fait jamais de commit

livraison = pour_lot2(session, dernier_id_traite)
for document_filtre, changement_detecte in livraison.paires:
    ...  # format de leypilot.mesure.entree (lot 2)
livraison.retenus  # (changement_id, raison) : rien n'est écarté en silence
```

Essais à la main, sans base :

```bash
python -m leypilot.collecte extraire donnees_exemple/lot1_corpus/an_I-2211.txt
python -m leypilot.collecte jorf --fichier JORF_20261122-003012.tar.gz
python -m leypilot.collecte senat --session 2025-2026 --texte 138
python -m leypilot.collecte bofip
python -m leypilot.collecte piste        # test de l'accès PISTE, le secret n'est jamais affiché
```

## Fichiers

| Fichier | Rôle |
|---|---|
| `sources/base.py` | Interface commune `recuperer(depuis)`, format `DocumentBrut`, téléchargement |
| `sources/jorf.py` | JO : archives quotidiennes de la DILA, sommaire et numéros de séquence |
| `sources/legi.py` | Codes consolidés (fonds LEGI de la DILA) : version actuelle des articles suivis |
| `sources/dila.py` | Outils communs aux fichiers XML de la DILA |
| `sources/assemblee.py` | Amendements de l'Assemblée nationale (archive JSON) |
| `sources/senat.py` | Amendements du Sénat (CSV « jeu complet ») |
| `sources/bofip.py` | Doctrine BOFiP (flux hebdomadaires numérotés, empreinte MD5) |
| `sources/piste.py` | Client de l'API Légifrance via PISTE (vérification ponctuelle, recours) |
| `textes.py` | Normalisation unique, empreintes `empreinte_texte` et `empreinte_etat` |
| `cibles.py` | Filtre large des documents, table cible (articles et subdivisions) |
| `formules.py` | Formules législatives (expressions régulières) et suivi des chapeaux |
| `schemas.py` | Format `Changement` et ses quatre règles de validation |
| `secours.py` | Lignes sans formule : « à revoir », lues par le LLM de secours si disponible |
| `comparaison_legi.py` | Écarts entre deux versions LEGI d'un article, confirmés par le JO |
| `completude.py` | Contrôle de complétude (A1) |
| `tache_nuit.py` | Un connecteur de la source à la base : table cible relue, erreurs et sources muettes tracées |
| `depot.py` | Enregistrement en base, versions, table cible en base, lecture pour le lot 2 |
| `corrections.py` | Correction humaine d'un changement « à revoir » (nouvelle ligne qui remplace l'ancienne) |
| `indicateurs.py` | Taux de textes manqués, taux de faux positifs du filtre |
| `vers_lot2.py` | Contrat 1 → 2 : `DocumentFiltre` et `ChangementDetecte` |
| `config.py` | Réglages lus dans le `.env` (PISTE, dossier des fichiers bruts) |

Tables (propriétaire P1, dans `leypilot/commun/modeles/collecte.py`) : `execution_collecte`, `document`, `cible`, `changement`. Pas de `mesure_id` dans `changement` : le lot 2 tient le lien dans `version_mesure`.

## Pilotage

- **La table `cible` fait foi.** Elle contient les articles, les subdivisions (CII dans l'article du CIR) et les mots-clés du filtre large. `charger_cibles` la remplit au premier démarrage, puis chaque collecte la relit (`lire_table_cible`) : ajouter, retirer ou périmer une ligne (`valide_du`, `valide_au`) change le filtrage dès la collecte suivante, sans toucher au code.
- **Aucune source ne tombe en silence.** Une source qui lève une erreur laisse une exécution « echec » avec son message ; une source qui ne renvoie rien laisse une exécution « ecart ».
- **Corrections.** Un humain corrige un changement « à revoir » avec `corriger_changement` : une nouvelle ligne (méthode « humain », `remplace_id`, `corrige_par`) est créée et part vers le lot 2 ; l'ancienne reste telle quelle et n'est plus transmise. Les règles mot pour mot s'appliquent aussi aux corrections.
- **Indicateurs.** `taux_textes_manques` (textes attendus mais absents ÷ textes attendus, échecs comptés à part) et `taux_faux_positifs` (documents retenus sans aucun changement utile ÷ documents retenus). La méthode est détaillée dans `indicateurs.py`.

## Contrats avec les autres lots

**Comparaison LEGI.** Quand une nouvelle version d'un article suivi arrive, le lot 1 la compare à la précédente, mot à mot (un nombre et son unité comptent pour un mot). Chaque écart est confronté aux changements lus dans le texte du JO qui a modifié l'article : mêmes valeurs, il est confirmé ; sinon il part « à revoir » (`desaccord_legi`). Ces changements servent au contrôle et ne partent pas vers le lot 2.

**Secours LLM.** Une ligne qui nomme un article suivi sans formule reconnue (exemple réel : amendement Sénat I-1521, « Le taux de 30 % … est augmenté à due concurrence… ») devient un changement « à revoir ». Si la couche LLM de P2 répond, sa lecture est vérifiée mot pour mot (passage et valeurs) puis transmise avec `a_revoir` vrai ; une valeur absente du texte fait rejeter la lecture.

**Fournit à P2** (`vers_lot2.py`, `depot.pour_lot2`) les documents filtrés et les changements rattachés à un dispositif, au format de `leypilot/mesure/entree.py` :

- `texte_source` = `document.texte`, déjà normalisé : son SHA-256 est `document.empreinte_texte` ;
- les clauses d'application (« … s'applique aux dépenses exposées à compter du … ») partent dans `conditions`, telles quelles ;
- l'étape vient du type de texte (amendement : dépôt, texte adopté : adoption, loi : publication) ou du sort de l'amendement (adopté : `adoption` ; rejeté, tombé, retiré, non soutenu, irrecevable : `rejet`) ;
- quand seul l'état d'un document change, ses changements repartent rattachés à la nouvelle version : c'est ainsi que le lot 2 apprend l'adoption ;
- les amendements de l'Assemblée et du Sénat sont relus en entier à chaque passage, sans filtre de date : un amendement déposé en octobre et adopté hier est bien revu ; ceux qui n'ont pas changé sont écartés par leur empreinte ;
- un amendement adopté ou rejeté est daté de son sort (date du vote), pas de son dépôt ; la date de dépôt reste dans `meta` ;
- ce qui ne part pas vers le lot 2 est listé avec sa raison (`livraison.retenus`), et un document sans date déclenche un écart dans `execution_collecte`.

**Reçoit de P5** le planificateur (6 h chaque jour, 19 h pendant le budget), la base, l'accès réseau aux sites officiels et le rangement du secret PISTE. Détail dans `docs/conception/lot1_besoins_plateforme.pdf`.

## Tests

```bash
pytest tests/unitaires/collecte tests/fil_rouge/test_fil_rouge_lot1.py
```

Le fil rouge fait passer le vrai amendement I-2211, le texte adopté puis la loi publiée par le lot 1 puis par le `SuiviMesures` du lot 2 : une seule mesure CII, statuts proposée, votée, publiée, applicable au 1er janvier 2025.

Le test `test_format_attendu_par_entree_du_lot_2` s'exécute dès que `leypilot/mesure/entree.py` (branche de P2) est fusionné ; il est ignoré avant.

## Points ouverts

- **Testé sur de vraies archives** (30 novembre au 2 décembre 2026, sur l'ordinateur de P1) : 5 archives JO, 3 archives LEGI et le fichier complet du Sénat pour le PLF 2026 (5 156 amendements). Les JO du 1er et du 2 décembre sont complets (80 et 110 textes sur 80 et 110). Ce test a corrigé quatre points : seul le sommaire de l'archive de la nuit est contrôlé (le soir, la DILA republie une partie du JO du jour et d'anciens JO), les anciens textes republiés ne sont plus retenus, le contenu des articles est lu dans `BLOC_TEXTUEL` (et non dans le sommaire vide `SM`), et un amendement rectifié (« I-74 rect. sexies ») reste le même document. Le fichier de l'Assemblée n'a pas encore été testé en vrai (très volumineux).
- **Secours LLM** : branché sur `ServiceLLM` (prompt `s2_secours.v1`), donc sur Groq dès que le `.env` contient `LLM_FOURNISSEUR=groq`, `LLM_MODELE=openai/gpt-oss-120b` et `LLM_CLE_API` (voir le README principal). Sans ces lignes, les lignes sans formule partent « à revoir » pour un humain.
- **LEGI** : seul le CGI est relié à son identifiant (`LEGITEXT000006069577`) ; ajouter le LPF quand son identifiant sera vérifié. Une première version reçue sert de référence : la création d'un article n'est donc pas encore signalée.
- **Source principale** : la répartition prévoit Légifrance via PISTE, le lot 1 propose les fichiers de la DILA (`docs/adr/0001-dila-source-principale.md`). Décision de groupe.
- **Type `version_consolidee`** (LEGI) : absent de `entree.TypeTexte` ; ces documents ne partent pas encore vers le lot 2.
- **Correspondance sort → étape** : proposition à valider avec P2.
- **Noms des paramètres** (taux du CII, plafond…) : à fixer par P3 ; d'ici là, `parametre` reprend l'objet de la formule (« taux », « année »).
