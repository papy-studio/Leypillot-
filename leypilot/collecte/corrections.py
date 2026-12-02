"""Correction humaine d'un changement « à revoir ».

Une correction ne modifie jamais la ligne existante : elle crée une **nouvelle ligne**
``changement`` qui la remplace (``remplace_id``), avec la méthode « humain » et le nom de
la personne (``corrige_par``). Deux raisons :

- le lot 2 lit les changements dont l'identifiant dépasse le dernier qu'il a traité ;
  une nouvelle ligne a un nouvel identifiant, donc la correction lui arrive ;
- la ligne d'origine reste telle quelle : on garde la trace de ce que la machine avait lu.

La correction passe par les mêmes règles que tout changement : chaque valeur doit figurer
mot pour mot dans le passage, et le passage doit figurer dans le texte du document.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from leypilot.collecte.depot import _ligne_changement, _schema
from leypilot.collecte.schemas import Changement, Methode, Passage, Statut
from leypilot.commun.modeles.collecte import ChangementExtrait, Document

CHAMPS_CORRIGEABLES = {
    "operation",
    "code",
    "article",
    "localisation",
    "dispositif",
    "parametre",
    "objet",
    "ancienne_valeur",
    "nouvelle_valeur",
    "clauses_application",
}


class CorrectionRefusee(ValueError):
    pass


def corriger_changement(
    session: Session,
    changement_id: int,
    corrige_par: str,
    passage: str | None = None,
    **corrections: Any,
) -> ChangementExtrait:
    """Crée la ligne corrigée et la renvoie. ``passage`` : nouveau passage cité, à
    chercher dans le texte du document (facultatif)."""
    origine = session.get(ChangementExtrait, changement_id)
    if origine is None:
        raise CorrectionRefusee(f"changement {changement_id} introuvable")
    if inconnus := set(corrections) - CHAMPS_CORRIGEABLES:
        raise CorrectionRefusee(f"champs non corrigeables : {sorted(inconnus)}")
    if not corrige_par.strip():
        raise CorrectionRefusee("le nom de la personne qui corrige est obligatoire")

    valeurs = _schema(origine).model_dump()
    valeurs.update(corrections)
    if passage is not None:
        document = session.get(Document, origine.document_id)
        texte = document.texte if document else ""
        debut = texte.find(passage)
        if debut < 0:
            raise CorrectionRefusee("le passage ne figure pas mot pour mot dans le document")
        valeurs["passage"] = Passage(
            document_id=origine.document_id, debut=debut, fin=debut + len(passage), texte=passage
        )
    valeurs |= {"methode": Methode.HUMAIN, "statut": Statut.OK, "motifs": []}
    valeurs.pop("cree_le", None)
    try:
        corrige = Changement.model_validate(valeurs)
    except ValueError as erreur:
        raise CorrectionRefusee(str(erreur)) from erreur

    ligne = _ligne_changement(corrige, origine.document_id)
    ligne.remplace_id = origine.id
    ligne.corrige_par = corrige_par.strip()
    session.add(ligne)
    session.flush()
    return ligne
