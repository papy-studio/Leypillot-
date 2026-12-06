"""Tables SQLAlchemy, un fichier par lot (chaque lot).

Importer ce paquet enregistre toutes les tables dans ``Base.metadata``.
"""

from leypilot.commun.modeles.alertes import (
    ActionOrm,
    ActionTypeOrm,
    AlerteOrm,
    AvisAlerteOrm,
    LectureAlerteOrm,
    ParametresConsultantOrm,
)
from leypilot.commun.modeles.calcul import Calcul, Impact, RegleProposee
from leypilot.commun.modeles.client import Client, ClientDispositif
from leypilot.commun.modeles.collecte import (
    ChangementExtrait,
    Cible,
    Document,
    ExecutionCollecte,
)
from leypilot.commun.modeles.llm import AppelLLM
from leypilot.commun.modeles.mesure import (
    Mesure,
    RattachementAValider,
    ResumeMesure,
    TransitionMesure,
    VersionMesure,
)
from leypilot.commun.modeles.plateforme import AbonnementPush, JournalDecision, Utilisateur

__all__ = [
    "ActionOrm",
    "ActionTypeOrm",
    "AlerteOrm",
    "AvisAlerteOrm",
    "LectureAlerteOrm",
    "ParametresConsultantOrm",
    "AbonnementPush",
    "AppelLLM",
    "Calcul",
    "ChangementExtrait",
    "Cible",
    "Client",
    "ClientDispositif",
    "Document",
    "ExecutionCollecte",
    "Impact",
    "JournalDecision",
    "Mesure",
    "RattachementAValider",
    "RegleProposee",
    "ResumeMesure",
    "TransitionMesure",
    "Utilisateur",
    "VersionMesure",
]
