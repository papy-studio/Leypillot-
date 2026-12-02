"""Création et désactivation des comptes consultants, en ligne de commande.

Pas d'inscription libre : les comptes sont créés par l'équipe. Il n'existe qu'un rôle,
consultant.

    python -m leypilot.api.comptes creer --email prenom.nom@exemple.fr --nom "Prénom Nom"
    python -m leypilot.api.comptes desactiver --email prenom.nom@exemple.fr
    python -m leypilot.api.comptes lister

Le mot de passe est demandé au clavier (ou lu sur l'entrée standard avec ``--stdin``).
"""

from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from leypilot.api.securite import hacher_mot_de_passe
from leypilot.commun.database import SessionLocal
from leypilot.commun.modeles.plateforme import Utilisateur

LONGUEUR_MINIMALE = 12


class ErreurCompte(ValueError):
    pass


def creer_compte(session: Session, email: str, nom: str, mot_de_passe: str) -> Utilisateur:
    email = email.strip().lower()
    if "@" not in email:
        raise ErreurCompte("Adresse e-mail invalide.")
    if len(mot_de_passe) < LONGUEUR_MINIMALE:
        raise ErreurCompte(f"Le mot de passe doit faire au moins {LONGUEUR_MINIMALE} caractères.")
    if session.scalar(select(Utilisateur).where(Utilisateur.email == email)):
        raise ErreurCompte(f"Un compte existe déjà pour {email}.")
    utilisateur = Utilisateur(
        email=email, nom=nom.strip(), mot_de_passe=hacher_mot_de_passe(mot_de_passe)
    )
    session.add(utilisateur)
    session.commit()
    return utilisateur


def desactiver_compte(session: Session, email: str) -> Utilisateur:
    utilisateur = session.scalar(
        select(Utilisateur).where(Utilisateur.email == email.strip().lower())
    )
    if utilisateur is None:
        raise ErreurCompte(f"Aucun compte pour {email}.")
    utilisateur.actif = False
    session.commit()
    return utilisateur


def main(arguments: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(prog="python -m leypilot.api.comptes")
    commandes = analyseur.add_subparsers(dest="commande", required=True)
    creer = commandes.add_parser("creer", help="créer un compte consultant")
    creer.add_argument("--email", required=True)
    creer.add_argument("--nom", required=True)
    creer.add_argument("--stdin", action="store_true", help="lire le mot de passe sur stdin")
    desactiver = commandes.add_parser("desactiver", help="désactiver un compte")
    desactiver.add_argument("--email", required=True)
    commandes.add_parser("lister", help="lister les comptes")
    options = analyseur.parse_args(arguments)

    with SessionLocal() as session:
        try:
            if options.commande == "creer":
                if options.stdin:
                    mot_de_passe = sys.stdin.readline().rstrip("\n")
                else:
                    mot_de_passe = getpass.getpass("Mot de passe : ")
                    if getpass.getpass("Confirmer : ") != mot_de_passe:
                        raise ErreurCompte("Les deux mots de passe diffèrent.")
                compte = creer_compte(session, options.email, options.nom, mot_de_passe)
                print(f"Compte consultant créé : {compte.email}")
            elif options.commande == "desactiver":
                compte = desactiver_compte(session, options.email)
                print(f"Compte désactivé : {compte.email}")
            else:
                for compte in session.scalars(select(Utilisateur).order_by(Utilisateur.email)):
                    etat = "actif" if compte.actif else "désactivé"
                    print(f"{compte.email}\t{compte.nom}\t{etat}")
        except ErreurCompte as erreur:
            print(f"Erreur : {erreur}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
