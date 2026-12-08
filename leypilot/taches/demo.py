"""Données de démonstration : le fil rouge du client B, de la collecte aux alertes.

    python -m leypilot.taches.demo --stdin  < fichier_contenant_le_mot_de_passe

Ce que la commande fait, sans rien supprimer :

1. crée les comptes consultants des clients fictifs s'ils n'existent pas
   (``consultant1@leypilot.demo`` à ``consultant3@leypilot.demo``, même mot de passe) ;
2. charge les six clients fictifs de la démonstration
   (``donnees_exemple/demo_clients_leyton.json``), tous dans le portefeuille de
   ``consultant1`` et chacun suivi pour un seul produit Leyton : deux pour le CII
   (dont le client B), deux pour le CIR, deux pour la JEI ;
3. enregistre, comme le ferait la collecte du lot 1, deux documents fictifs de
   l'Assemblée nationale : l'amendement qui ramène le taux du CII de 20 % (taux en
   vigueur, lu dans la loi) à 10 %, puis le texte adopté. Les dates sont calées sur
   aujourd'hui : entrée en vigueur au 1er janvier suivant, soit quelques semaines pour
   agir. Le client B (400 000 € de dépenses) passe de 80 000 € à 40 000 € ;
4. lance la chaîne de nuit : lot 2 (mesures), lot 3 (chiffrage), lot 4 (alertes, actions).

Les documents sont marqués « fictif » : ce ne sont pas de vrais textes officiels.
Relancer la commande ne crée pas de doublon.

Avec ``--sans-textes``, seuls les comptes et les clients sont chargés (étapes 1 et 2) :
c'est la base de départ de la démonstration avec le site source-demo, où les textes
sont déposés en direct.
"""

from __future__ import annotations

import argparse
import getpass
import logging
import sys
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from leypilot.api.comptes import creer_compte
from leypilot.calcul.clients import CLIENTS_DEMO, charger_clients_fictifs
from leypilot.collecte import depot
from leypilot.collecte.completude import Rapport
from leypilot.collecte.sources.base import Collecte, DocumentBrut, Source, TypeTexte
from leypilot.collecte.textes import normaliser
from leypilot.commun.modeles.plateforme import Utilisateur

journal = logging.getLogger(__name__)

URL_AN = "https://www.assemblee-nationale.fr/"
PASSAGE = (
    "I. – À la quatrième phrase du premier alinéa du I de l'article 244 quater B du code "
    "général des impôts, "
    "le taux : « 20 % » est remplacé par le taux : « 10 % ». "
    "II. – Le I s'applique aux dépenses exposées à compter du 1er janvier {annee}."
)


def documents_demo(aujourd_hui: date) -> list[DocumentBrut]:
    """L'amendement (déposé il y a cinq semaines) puis le texte adopté (il y a trois jours)."""
    annee = aujourd_hui.year + 1
    passage = PASSAGE.format(annee=annee)
    dossier = f"PLF{annee}-DEMO"
    return [
        DocumentBrut(
            source=Source.AN,
            identifiant=f"DEMO-AMANR-{annee}-I-1234",
            nature="AMENDEMENT",
            type_texte=TypeTexte.AMENDEMENT,
            titre=f"Amendement n° I-1234 (fictif) au projet de loi de finances pour {annee}",
            date_document=aujourd_hui - timedelta(days=35),
            url_officielle=URL_AN,
            texte=normaliser(passage),
            etat={"sort": None},
            dossier_legislatif=dossier,
            numero_amendement="I-1234",
        ),
        DocumentBrut(
            source=Source.AN,
            identifiant=f"DEMO-TA-{annee}",
            nature="TEXTE_ADOPTE",
            type_texte=TypeTexte.TEXTE_ADOPTE,
            titre=f"Projet de loi de finances pour {annee}, texte adopté (fictif)",
            date_document=aujourd_hui - timedelta(days=3),
            url_officielle=URL_AN,
            texte=normaliser(f"Article 27\n\n{passage}"),
            etat={"etat": "adopté"},
            dossier_legislatif=dossier,
            etape="adoption",
        ),
    ]


def comptes_demo(session: Session, mot_de_passe: str) -> list[int]:
    """Les trois comptes consultants de la démonstration (identifiants 1, 2, 3) ; le
    portefeuille de démonstration est entièrement chez consultant1."""
    attendus = [1, 2, 3]
    crees = []
    for numero in attendus:
        if session.get(Utilisateur, numero) is not None:
            continue
        email = f"consultant{numero}@leypilot.demo"
        if session.scalar(select(Utilisateur).where(Utilisateur.email == email)) is not None:
            continue
        compte = creer_compte(session, email, f"Consultant démo {numero}", mot_de_passe)
        if compte.id != numero:
            raise SystemExit(
                f"Le compte {email} a reçu l'identifiant {compte.id} au lieu de {numero} : "
                "lancer la démonstration sur une base neuve."
            )
        crees.append(compte.id)
    session.flush()
    return crees


def charger_demo(
    session: Session, mot_de_passe: str, aujourd_hui: date, avec_textes: bool = True
) -> None:
    comptes = comptes_demo(session, mot_de_passe)
    clients = charger_clients_fictifs(session, CLIENTS_DEMO)
    if avec_textes:
        documents = documents_demo(aujourd_hui)
        rapport = Rapport(len(documents), len(documents), [])
        depot.enregistrer_collecte(
            session, Collecte(Source.AN, "demonstration", documents, rapport, len(documents))
        )
    session.commit()
    journal.info("Démo : %d compte(s) créé(s), %d client(s) fictif(s).", len(comptes), len(clients))


def main(arguments: list[str] | None = None) -> int:
    from leypilot.commun.config import reglages
    from leypilot.commun.database import SessionLocal
    from leypilot.taches.chiffrage import executer_chiffrage
    from leypilot.taches.generer_alertes import executer_alertes
    from leypilot.taches.suivi_mesures import executer_suivi_mesures

    analyseur = argparse.ArgumentParser(prog="python -m leypilot.taches.demo")
    analyseur.add_argument("--stdin", action="store_true", help="lire le mot de passe sur stdin")
    analyseur.add_argument(
        "--sans-textes",
        action="store_true",
        help="comptes et clients seulement : les textes viendront du site source-demo",
    )
    options = analyseur.parse_args(arguments)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if options.stdin:
        mot_de_passe = sys.stdin.readline().rstrip("\n")
    else:
        mot_de_passe = getpass.getpass("Mot de passe des comptes de démonstration : ")

    fuseau = reglages.collecte_fuseau_horaire
    with SessionLocal() as session:
        charger_demo(session, mot_de_passe, date.today(), avec_textes=not options.sans_textes)
    if options.sans_textes:
        print(
            "Comptes et clients fictifs chargés, aucun texte : déposer les textes sur source-demo."
        )
        print("Connexion : consultant1@leypilot.demo.")
        return 0
    print("Lot 2 :", executer_suivi_mesures(SessionLocal, fuseau, reglages).resume())
    print("Lot 3 :", executer_chiffrage(SessionLocal, fuseau).resume())
    creees, _ = executer_alertes(SessionLocal, fuseau)
    print(f"Lot 4 : {creees} alerte(s) à jour.")
    print("Connexion : consultant1@leypilot.demo (portefeuille du client B).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
