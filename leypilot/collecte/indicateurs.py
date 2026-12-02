"""Indicateurs du lot 1 demandés par la répartition.

**Taux de textes manqués** = textes attendus mais absents ÷ textes attendus, sur les
passages qui ont une référence à laquelle se comparer (sommaire du JO, numéros
d'amendement, numéros de flux BOFiP). Les passages en échec sont comptés à part : une
source en panne n'est pas un taux, c'est une alerte.

**Taux de faux positifs du filtre** = documents retenus par le filtre large dont aucun
changement ne touche un dispositif (ni rattaché, ni « à revoir ») ÷ documents retenus.
C'est une mesure automatique et prudente : un texte retenu à tort ne produit aucun
changement utile. Elle pourra être affinée par l'avis des consultants (« hors sujet »)
quand le lot 4 l'enregistrera. Les versions consolidées (LEGI) sont exclues : elles ne
passent pas par le filtre large, seulement par la table cible.

Mesure de référence du rappel (fait pendant la conception) : sur la loi de finances
pour 2025, les 5 articles signalés par l'actualité BOFiP du 13 août 2025 ont tous été
retrouvés.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from leypilot.collecte.schemas import Motif
from leypilot.collecte.sources.base import Source
from leypilot.commun.modeles.collecte import ChangementExtrait, Document, ExecutionCollecte


@dataclass(frozen=True)
class Indicateur:
    numerateur: int
    denominateur: int

    @property
    def taux(self) -> float | None:
        return self.numerateur / self.denominateur if self.denominateur else None


@dataclass(frozen=True)
class TextesManques:
    manques: Indicateur
    passages_en_echec: int


def taux_textes_manques(
    session: Session, debut: datetime, fin: datetime, source: Source | None = None
) -> TextesManques:
    requete = select(ExecutionCollecte).where(
        ExecutionCollecte.debut >= debut, ExecutionCollecte.debut < fin
    )
    if source is not None:
        requete = requete.where(ExecutionCollecte.source == source)
    manquants = attendus = echecs = 0
    for execution in session.scalars(requete):
        if execution.statut == "echec":
            echecs += 1
            continue
        attendus += execution.nb_attendus or 0
        manquants += execution.nb_manquants or 0
    return TextesManques(Indicateur(manquants, attendus), echecs)


def taux_faux_positifs(session: Session, debut: datetime, fin: datetime) -> Indicateur:
    documents = select(Document.id).where(
        Document.collecte_le >= debut,
        Document.collecte_le < fin,
        Document.version == 1,  # un texte compte une fois, à sa première réception
        Document.source != Source.LEGI,
    )
    total = session.scalar(select(func.count()).select_from(documents.subquery())) or 0
    utiles = select(ChangementExtrait.document_id).where(
        ChangementExtrait.document_id.in_(documents),
        ChangementExtrait.dispositif.is_not(None),
    )
    nb_utiles = session.scalar(select(func.count(func.distinct(utiles.subquery().c.document_id))))
    # Un changement « à revoir » sans dispositif (article inconnu) n'est pas un faux positif :
    # un humain doit d'abord le lire.
    a_lire = {
        ligne.document_id
        for ligne in session.scalars(
            select(ChangementExtrait).where(
                ChangementExtrait.document_id.in_(documents),
                ChangementExtrait.dispositif.is_(None),
            )
        )
        if any(m != Motif.HORS_CIBLE for m in ligne.motifs)
    }
    deja_utiles = set(session.scalars(utiles))
    faux = total - (nb_utiles or 0) - len(a_lire - deja_utiles)
    return Indicateur(max(faux, 0), total)
