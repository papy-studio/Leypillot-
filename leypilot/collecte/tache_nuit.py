"""Tâche de nuit du lot 1 : un connecteur, de la source jusqu'à la base, sans jamais
échouer en silence. Point d'entrée pour le planificateur de P5.

    for connecteur in connecteurs:
        executer_connecteur(session, connecteur, depuis=hier)
    session.commit()

Pour chaque connecteur :

- la table ``cible`` est relue en base et sert de filtre pendant tout le passage ;
- chaque fichier reçu est enregistré dans un point de sauvegarde : un fichier qui fait
  échouer l'enregistrement n'annule pas les fichiers précédents ;
- si la source lève une erreur (site indisponible, archive corrompue) : une ligne
  ``execution_collecte`` au statut « echec », avec le message ;
- si la source ne renvoie rien : une ligne au statut « ecart » (« la source n'a rien
  renvoyé »), comme le demande le cahier technique.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Session

from leypilot.collecte.cibles import utiliser_table
from leypilot.collecte.depot import ResultatCollecte, enregistrer_collecte, lire_table_cible
from leypilot.collecte.sources.base import Connecteur, Source
from leypilot.commun.base import maintenant
from leypilot.commun.llm import ServiceLLM
from leypilot.commun.modeles.collecte import ExecutionCollecte

journal = logging.getLogger(__name__)

RIEN_RENVOYE = "la source n'a rien renvoyé"


@dataclass
class BilanConnecteur:
    source: Source
    resultats: list[ResultatCollecte] = field(default_factory=list)
    erreur: str | None = None  # message de l'échec, s'il y en a eu un
    execution_ids: list[int] = field(default_factory=list)


def _execution(session: Session, source: Source, statut: str, message: str) -> int:
    execution = ExecutionCollecte(
        source=source,
        statut=statut,
        message=message,
        ecarts=[message] if statut == "ecart" else [],
        fin=maintenant(),
    )
    session.add(execution)
    session.flush()
    return execution.id


def executer_connecteur(
    session: Session,
    connecteur: Connecteur,
    depuis: date,
    service: ServiceLLM | None = None,
) -> BilanConnecteur:
    bilan = BilanConnecteur(source=connecteur.source)
    with utiliser_table(lire_table_cible(session)):
        try:
            for collecte in connecteur.recuperer(depuis):
                with session.begin_nested():
                    resultat = enregistrer_collecte(session, collecte, service)
                bilan.resultats.append(resultat)
                bilan.execution_ids.append(resultat.execution_id)
        except Exception as erreur:  # noqa: BLE001 : toute erreur de source doit être tracée
            bilan.erreur = f"{type(erreur).__name__} : {erreur}"
            journal.exception("Collecte %s en échec", connecteur.source)
            bilan.execution_ids.append(
                _execution(session, connecteur.source, "echec", bilan.erreur)
            )
            return bilan
    if not bilan.resultats:
        bilan.execution_ids.append(
            _execution(session, connecteur.source, "ecart", f"{RIEN_RENVOYE} depuis le {depuis}")
        )
    return bilan
