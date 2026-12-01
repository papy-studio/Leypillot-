"""Suivi après envoi : relance des alertes urgentes non lues, part d'alertes utiles."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, Mapping, Optional

from .modeles import ParametresConsultant


@dataclass(frozen=True)
class AlerteSuivie:
    id: int
    consultant_id: int
    niveau: str
    version: int
    mis_a_jour_le: datetime
    nb_relances: int
    derniere_relance_le: Optional[datetime]


def alertes_a_relancer(
    alertes: Iterable[AlerteSuivie],
    versions_lues: Mapping[int, int],          # alerte_id -> version lue
    parametres: Mapping[int, ParametresConsultant],
    maintenant: datetime,
) -> list[int]:
    """Ids des alertes URGENTES dont la version courante n'a pas été lue après
    ``relance_heures``, dans la limite de ``nb_relances_max``."""
    a_relancer = []
    for a in alertes:
        if a.niveau != "urgent":
            continue
        if versions_lues.get(a.id, 0) >= a.version:
            continue
        p = parametres.get(a.consultant_id) or ParametresConsultant(consultant_id=a.consultant_id)
        if a.nb_relances >= p.nb_relances_max:
            continue
        depuis = a.derniere_relance_le or a.mis_a_jour_le
        if maintenant - depuis >= timedelta(hours=p.relance_heures):
            a_relancer.append(a.id)
    return a_relancer


def part_alertes_utiles(avis_utile: Iterable[bool]) -> Optional[float]:
    """Part d'alertes jugées utiles parmi celles qui ont reçu un avis (None si aucun avis)."""
    avis = list(avis_utile)
    if not avis:
        return None
    return round(sum(avis) / len(avis), 4)
