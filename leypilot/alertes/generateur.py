"""Génération des alertes de phase 1 (« la loi bouge ») — S5 / G1.

Fonction pure : aucune base de données ici. Le dépôt (``depot.py``) lit les
entrées et enregistre les sorties ; la tâche planifiée (``leypilot/taches``)
enchaîne les deux.

Règles :
* Entrées : les mesures (table ``mesure``, lot 2) et leurs impacts par client
  (table ``impact``, lot 3). Les montants viennent de P3, jamais d'un LLM.
* Regroupement : une alerte par (consultant, mesure, phase). Une nouvelle
  étape (statut, date, valeur ou chiffrage de P3 modifié) met à jour l'alerte
  existante (``est_mise_a_jour=True``) ; sans changement, rien n'est émis.
* Filtre : une NOUVELLE alerte n'est créée que si ``score >= seuil_score``.
  Une alerte déjà ouverte est toujours mise à jour (le consultant suit la mesure).
* Volume : ``max_alertes_par_jour`` plafonne les NOUVELLES alertes « information »,
  les mieux notées d'abord. Les alertes « urgentes » et les mises à jour
  ne sont jamais coupées par le plafond.
* Mesure abandonnée / censurée : mise à jour de l'alerte existante (niveau
  information) pour clore le suivi ; aucune nouvelle alerte.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import cast

from .modeles import (
    AlerteCalculee,
    ClientConcerne,
    ExpositionClient,
    MesureEntrante,
    Niveau,
    ParametresConsultant,
)
from .seuil import STATUTS_FERMES, calculer_score, determiner_niveau, jours_restants

LIBELLES_STATUT = {
    "proposee": "proposée",
    "votee": "votée",
    "publiee": "publiée au JO",
    "appliquee": "en vigueur",
    "abandonnee": "abandonnée",
}


@dataclass(frozen=True)
class EtatAlerteExistante:
    """Ce qu'on sait d'une alerte déjà en base, pour décider d'une mise à jour."""

    statut_mesure: str
    empreinte_etape: str  # statut|date|valeur|chiffrage de P3 à la dernière version


@dataclass
class ResultatGeneration:
    alertes: list[AlerteCalculee] = field(default_factory=list)
    ecartees: list[dict] = field(
        default_factory=list
    )  # journal : pourquoi une mesure n'a pas été notifiée


def _n(d: Decimal | None) -> str:
    """Forme canonique d'un montant (120000.00 et 120000 donnent la même chaîne)."""
    return "-" if d is None else format(d.normalize(), "f")


def empreinte_etape(m: MesureEntrante, expos: Iterable[ExpositionClient] = ()) -> str:
    """Change quand la mesure change d'étape OU quand P3 modifie le chiffrage."""
    expos = list(expos)
    total_aide = sum((e.aide_exposee_eur for e in expos), Decimal("0"))
    ecarts = [e.ecart_eur for e in expos if e.ecart_eur is not None]
    total_ecart = sum(ecarts, Decimal("0")) if ecarts else None
    parties = (m.statut, m.date_entree_vigueur, m.nouvelle_valeur, len(expos))
    return "|".join(map(str, parties)) + f"|{_n(total_aide)}|{_n(total_ecart)}"


def _format_valeur(v) -> str:
    if v is None:
        return "∅"
    if isinstance(v, float) and 0 < v < 1:
        return f"{v * 100:g} %"
    return str(v)


def construire_titre(m: MesureEntrante) -> str:
    statut = LIBELLES_STATUT.get(m.statut, m.statut)
    titre = (
        f"{m.dispositif} · {m.parametre.replace('_', ' ')} : "
        f"{_format_valeur(m.ancienne_valeur)} → {_format_valeur(m.nouvelle_valeur)} ({statut})"
    )
    if m.a_verifier:
        titre += " · à vérifier"
    return titre


def generer_alertes(
    mesures: Iterable[MesureEntrante],
    expositions: Iterable[ExpositionClient],
    parametres: Mapping[int, ParametresConsultant],
    aujourd_hui: date,
    alertes_existantes: Mapping[tuple[int, int], EtatAlerteExistante] | None = None,
    nouvelles_deja_creees_aujourdhui: Mapping[int, int] | None = None,
) -> ResultatGeneration:
    """Calcule les alertes de phase 1 pour tous les consultants de ``parametres``."""
    alertes_existantes = alertes_existantes or {}
    deja = nouvelles_deja_creees_aujourdhui or {}
    mesures = list(mesures)

    # index (consultant, mesure) -> impacts chiffrés par P3 sur les clients de ce consultant
    index: dict[tuple[int, int], list[ExpositionClient]] = defaultdict(list)
    for e in expositions:
        index[(e.consultant_id, e.mesure_id)].append(e)

    res = ResultatGeneration()

    for consultant_id, params in parametres.items():
        candidates_nouvelles: list[AlerteCalculee] = []

        for m in mesures:
            cle = (consultant_id, m.id)
            existante = alertes_existantes.get(cle)
            expos = index.get((consultant_id, m.id), [])

            def ecarter(raison: str, consultant_id: int = consultant_id, m=m) -> None:
                res.ecartees.append(
                    {"consultant_id": consultant_id, "mesure_id": m.id, "raison": raison}
                )

            if existante and existante.empreinte_etape == empreinte_etape(m, expos):
                ecarter("aucune nouvelle étape depuis la dernière version")
                continue

            if m.statut in STATUTS_FERMES:
                if existante:
                    res.alertes.append(
                        _alerte(
                            m,
                            expos,
                            params,
                            aujourd_hui,
                            consultant_id,
                            forcer_information=True,
                            mise_a_jour=True,
                        )
                    )
                else:
                    ecarter(f"mesure {m.statut} sans alerte ouverte")
                continue

            if not existante:
                if m.dispositif not in params.dispositifs_suivis:
                    ecarter(f"dispositif {m.dispositif} non suivi par le consultant")
                    continue
                if not expos and not params.inclure_sans_client:
                    ecarter("aucun client du portefeuille touché (aucun impact de P3)")
                    continue

            alerte = _alerte(
                m, expos, params, aujourd_hui, consultant_id, mise_a_jour=existante is not None
            )

            if existante:
                res.alertes.append(alerte)
            elif alerte.score >= params.seuil_score:
                candidates_nouvelles.append(alerte)
            else:
                ecarter(f"score {alerte.score} < seuil {params.seuil_score}")

        # plafond de volume sur les nouvelles alertes « information »
        urgentes = [a for a in candidates_nouvelles if a.niveau == "urgent"]
        infos = sorted(
            (a for a in candidates_nouvelles if a.niveau == "information"),
            key=lambda a: a.score,
            reverse=True,
        )
        if params.max_alertes_par_jour is not None:
            places = max(
                0, params.max_alertes_par_jour - deja.get(consultant_id, 0) - len(urgentes)
            )
            for a in infos[places:]:
                res.ecartees.append(
                    {
                        "consultant_id": consultant_id,
                        "mesure_id": a.mesure_id,
                        "raison": f"plafond de {params.max_alertes_par_jour} alertes/jour atteint",
                    }
                )
            infos = infos[:places]
        res.alertes.extend(urgentes + infos)

    return res


def _alerte(
    m: MesureEntrante,
    expos: list[ExpositionClient],
    params: ParametresConsultant,
    aujourd_hui: date,
    consultant_id: int,
    *,
    forcer_information: bool = False,
    mise_a_jour: bool = False,
) -> AlerteCalculee:
    score, detail = calculer_score(m, expos, params, aujourd_hui)
    if forcer_information:
        niveau, raisons = "information", [f"mesure {m.statut} : fin du suivi"]
    else:
        niveau, raisons = determiner_niveau(m, expos, params, aujourd_hui)
    detail["niveau_raisons"] = raisons
    detail["empreinte_etape"] = empreinte_etape(m, expos)

    clients = sorted(
        (
            ClientConcerne(
                client_id=e.client_id,
                raison_sociale=e.raison_sociale,
                aide_exposee_eur=e.aide_exposee_eur,
                ecart_eur=e.ecart_eur,
                profil_complet=e.profil_complet,
            )
            for e in expos
        ),
        key=lambda c: c.aide_exposee_eur,
        reverse=True,
    )
    return AlerteCalculee(
        consultant_id=consultant_id,
        mesure_id=m.id,
        phase="changement",
        niveau=cast(Niveau, niveau),
        score=score,
        statut_mesure=m.statut,
        aide_exposee_eur=sum((c.aide_exposee_eur for c in clients), Decimal("0")),
        ecart_eur=_somme_ecarts(clients),
        nb_clients=len(clients),
        clients_concernes=clients,
        jours_restants=jours_restants(m, aujourd_hui),
        titre=construire_titre(m),
        resume=m.resume,
        detail_score=detail,
        est_mise_a_jour=mise_a_jour,
    )


def _somme_ecarts(clients: list[ClientConcerne]) -> Decimal | None:
    ecarts = [c.ecart_eur for c in clients if c.ecart_eur is not None]
    return sum(ecarts, Decimal("0")) if ecarts else None
