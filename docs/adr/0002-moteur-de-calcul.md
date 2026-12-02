\# ADR 0002 · Moteur de calcul : Python maison plutôt qu'OpenFisca



\- \*\*Date :\*\* 2026-11-29

\- \*\*Statut :\*\* proposée

\- \*\*Auteur :\*\* Personne 3



\## Contexte



Leypilot doit chiffrer en euros l'effet d'une mesure (CIR, CII, JEI) pour chaque client. Le calcul doit être déterministe (le LLM ne produit jamais un montant), versionné, rejouable et explicable étape par étape.



\## Décision



Un moteur Python maison (`leypilot/calcul/`) qui lit des paramètres YAML datés avec leur source Légifrance (`openfisca\_leypilot/parametres/`). Il compare « loi sans la mesure » et « loi avec la mesure », renvoie une trace lisible et une empreinte qui change dès que le client, les entrées, les règles ou le moteur changent.



\## Alternatives étudiées



\- OpenFisca : moteur reconnu, réformes intégrées. Mais un modèle à construire de zéro pour 3 dispositifs seulement, plus long à apprendre pour l'équipe.

\- Python maison : simple, rapide à écrire et à tester, mêmes fichiers YAML. Il faut écrire nous-mêmes la gestion des dates et des réformes.



\## Conséquences



\- P4 lit les montants et le statut dans la table `impact` ; P5 affiche la trace de la table `calcul`.

\- Les paramètres restent en YAML datés : un passage à OpenFisca plus tard reste possible.

\- Toute nouvelle règle passe par la validation d'un consultant avant d'entrer dans le YAML (pas de rôle expert, décision d'équipe).



