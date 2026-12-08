"""Portefeuille du consultant pour l'interface (``/api/portefeuille``), en lecture seule.

Rassemble, au format des écrans validés (``web/src/data.ts``), ce que produisent les lots :
les mesures (lot 2), les impacts chiffrés par client (lot 3), les alertes et les actions
proposées (lot 4). Un consultant ne voit que ses clients et ses alertes.

Conventions de l'interface : ``atStake`` est l'aide perdue en euros (positive) ; ``impact``
et ``amount`` sont signés (négatifs = perte).
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from leypilot.alertes import depot
from leypilot.api.securite import ConsultantDep, SessionDep
from leypilot.calcul.enregistrement import calculs_actuels
from leypilot.commun.modeles.alertes import (
    ActionOrm,
    ActionTypeOrm,
    AlerteOrm,
    LectureAlerteOrm,
)
from leypilot.commun.modeles.calcul import Impact
from leypilot.commun.modeles.client import Client, ClientDispositif
from leypilot.commun.modeles.collecte import Document
from leypilot.commun.modeles.mesure import Mesure
from leypilot.mesure.requetes import dernier_resume
from leypilot.mesure.schemas import StatutMesure

routeur = APIRouter(prefix="/api/portefeuille", tags=["portefeuille"])

NOM_SOURCE = {
    "JORF": "Journal officiel",
    "LEGI": "Légifrance",
    "AN": "Assemblée nationale",
    "SENAT": "Sénat",
    "BOFIP": "BOFiP-Impôts",
    "DEMO": "source-demo (fictif)",
}
NOM_PARAMETRE = {"taux": "Taux", "plafond_depenses": "Plafond des dépenses"}
MOIS = "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split()
STATUTS_NON_CHIFFRES = {"non_concerne"}


def _ecart_fiable(impact: Impact) -> Decimal | None:
    """L'écart compte comme argent en jeu seulement si le chiffrage est « ok » (même
    règle que le lot 4) ; un chiffrage « à vérifier » reste visible dans la fiche client."""
    return impact.ecart if impact.statut_chiffrage == "ok" else None


def _date_courte(jour: date | None) -> str | None:
    return None if jour is None else f"{jour.day} {MOIS[jour.month - 1]}"


def _date_longue(jour: date | None) -> str | None:
    if jour is None:
        return None
    nom = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre"
    return f"{'1er' if jour.day == 1 else jour.day} {nom.split()[jour.month - 1]} {jour.year}"


def _semaines(jours: int | None) -> int | None:
    return None if jours is None or jours < 0 else max(1, math.ceil(jours / 7))


FORMES_JURIDIQUES = {"SA", "SAS", "SASU", "SARL", "EURL", "SCI", "SNC"}


def _initiales(nom: str) -> str:
    mots = [m for m in nom.split() if m[:1].isalpha() and m.upper() not in FORMES_JURIDIQUES]
    return "".join(m[0] for m in (mots or nom.split())[:2]).upper()


def _euros(valeur: Decimal | None) -> float | None:
    return None if valeur is None else float(valeur)


def _titre(mesure: Mesure) -> str:
    parametre = NOM_PARAMETRE.get(mesure.parametre, mesure.parametre.capitalize())
    valeurs = ""
    if mesure.ancienne_valeur and mesure.nouvelle_valeur:
        valeurs = f" : {mesure.ancienne_valeur} → {mesure.nouvelle_valeur}"
    return f"{parametre} du {mesure.dispositif}{valeurs}"


def _reference(mesure: Mesure) -> str:
    if mesure.numeros_amendement:
        return f"Amendement n° {', '.join(mesure.numeros_amendement)}"
    if mesure.nor:
        return f"NOR {mesure.nor}"
    return mesure.dossier_legislatif or mesure.article_vise


def _source(session: Session, mesure: Mesure) -> str:
    premiere = min(mesure.versions, key=lambda v: (v.date_document, v.id), default=None)
    document = session.get(Document, premiere.document_id) if premiere else None
    return NOM_SOURCE.get(str(document.source), str(document.source)) if document else "—"


def _mesures_suivies(session: Session) -> list[Mesure]:
    return list(
        session.scalars(
            select(Mesure).where(Mesure.statut != StatutMesure.ABANDONNEE).order_by(Mesure.id)
        )
    )


def _impacts(session: Session, client_ids: list[int]) -> list[Impact]:
    if not client_ids:
        return []
    return list(
        session.scalars(
            select(Impact)
            .join(Mesure, Mesure.id == Impact.mesure_id)
            .where(
                Impact.client_id.in_(client_ids),
                Mesure.statut != StatutMesure.ABANDONNEE,
                Impact.statut_chiffrage.not_in(STATUTS_NON_CHIFFRES),
            )
        )
    )


def _seuils(session: Session, consultant_id: int) -> tuple[Decimal, int]:
    try:
        parametres = depot.lire_parametres_consultant(session, consultant_id)
    except Exception:  # noqa: BLE001 - table du lot 4 absente : seuils par défaut
        session.rollback()
        return Decimal(50000), 60
    return Decimal(parametres.seuil_urgence_eur), parametres.delai_urgence_jours


def _priorite(
    en_jeu: Decimal, jours: int | None, seuil: Decimal, delai: int, alerte_urgente: bool = False
) -> str:
    if alerte_urgente:  # le lot 4 a déjà tranché
        return "urgent"
    montant = en_jeu >= seuil
    proche = jours is not None and 0 <= jours <= delai
    if en_jeu > 0 and montant and proche:
        return "urgent"
    if en_jeu > 0 and (montant or proche):
        return "suivre"
    return "sous-seuil"


def _vue_mesure(session: Session, mesure: Mesure, impacts: list[Impact]) -> dict:
    ecarts = [e for i in impacts if (e := _ecart_fiable(i)) is not None]
    return {
        "id": str(mesure.id),
        "title": _titre(mesure),
        "short": _reference(mesure),
        "source": _source(session, mesure),
        "ref": mesure.article_vise,
        "stage": str(mesure.statut),
        "dispositif": str(mesure.dispositif),
        "clients": len(impacts),
        "detected": _date_courte(mesure.cree_le.date()),
        "impact": -float(sum(ecarts, Decimal(0))) if ecarts else None,
        "validated": bool(impacts) and all(i.statut_chiffrage == "ok" for i in impacts),
        "effective": _date_longue(mesure.date_entree_vigueur),
        "resume": (r.texte if (r := dernier_resume(session, mesure.id)) else None),
    }


def _vue_client(
    client: Client,
    dispositifs: list[str],
    impacts: list[Impact],
    mesures: dict[int, Mesure],
    aujourd_hui: date,
    seuils: tuple[Decimal, int],
    urgents: frozenset[int] | set[int] = frozenset(),
) -> dict:
    en_jeu = sum((e for i in impacts if (e := _ecart_fiable(i)) and e > 0), Decimal(0))
    delais = [
        (m.date_entree_vigueur - aujourd_hui).days
        for i in impacts
        if (m := mesures.get(i.mesure_id)) and m.date_entree_vigueur
    ]
    jours = min((d for d in delais if d >= 0), default=None)
    return {
        "id": str(client.id),
        "name": client.raison_sociale,
        "sector": f"NAF {client.secteur_naf}" if client.secteur_naf else "Secteur non renseigné",
        "city": client.taille or "",
        "initials": _initiales(client.raison_sociale),
        "dispositifs": dispositifs,
        "activeMeasures": len(impacts),
        "atStake": float(en_jeu),
        "weeks": _semaines(jours),
        "priority": _priorite(en_jeu, jours, *seuils, alerte_urgente=client.id in urgents),
        "tag": "Client B" if client.code == "CLI-B" else None,
        "profilComplet": client.profil_complet,
    }


def _vue_alerte(alerte: AlerteOrm, lue: bool) -> dict:
    clients = sorted(
        alerte.clients_concernes or [],
        key=lambda c: float(c.get("ecart_eur") or 0),
        reverse=True,
    )
    principal = clients[0] if clients else None
    ecart = principal.get("ecart_eur") if principal else None
    if lue:
        etat = "traitees"
    elif alerte.niveau == "urgent":
        etat = "urgentes"
    else:
        etat = "a-traiter"
    return {
        "id": str(alerte.id),
        "clientId": str(principal["client_id"]) if principal else None,
        "clientName": principal.get("raison_sociale") if principal else None,
        "measureId": str(alerte.mesure_id),
        "priority": "urgent"
        if alerte.niveau == "urgent"
        else ("suivre" if ecart and float(ecart) > 0 else "sous-seuil"),
        "title": alerte.titre,
        "detail": alerte.resume or "",
        "amount": -float(ecart) if ecart else None,
        "weeks": _semaines(alerte.jours_restants),
        "status": etat,
        "nbClients": alerte.nb_clients,
    }


def _portefeuille(session: Session, consultant_id: int, aujourd_hui: date) -> dict:
    clients = list(
        session.scalars(
            select(Client).where(Client.consultant_id == consultant_id).order_by(Client.id)
        )
    )
    ids = [c.id for c in clients]
    dispositifs: dict[int, list[str]] = defaultdict(list)
    if ids:
        for client_id, dispositif in session.execute(
            select(ClientDispositif.client_id, ClientDispositif.dispositif)
            .where(ClientDispositif.client_id.in_(ids))
            .distinct()
            .order_by(ClientDispositif.client_id, ClientDispositif.dispositif)
        ):
            dispositifs[client_id].append(dispositif)
    mesures = {m.id: m for m in _mesures_suivies(session)}
    impacts = _impacts(session, ids)
    par_client: dict[int, list[Impact]] = defaultdict(list)
    par_mesure: dict[int, list[Impact]] = defaultdict(list)
    for impact in impacts:
        par_client[impact.client_id].append(impact)
        par_mesure[impact.mesure_id].append(impact)
    seuils = _seuils(session, consultant_id)
    urgents = _clients_urgents(session, consultant_id)
    return {
        "thresholds": {"amount": float(seuils[0]), "weeks": max(1, seuils[1] // 7)},
        "clients": [
            _vue_client(
                c, dispositifs[c.id], par_client[c.id], mesures, aujourd_hui, seuils, urgents
            )
            for c in clients
        ],
        "measures": [_vue_mesure(session, m, par_mesure[m.id]) for m in mesures.values()],
        "alerts": _alertes(session, consultant_id),
    }


def _clients_urgents(session: Session, consultant_id: int) -> set[int]:
    """Clients cités dans une alerte urgente du consultant (lot 4)."""
    try:
        listes = session.scalars(
            select(AlerteOrm.clients_concernes).where(
                AlerteOrm.consultant_id == consultant_id, AlerteOrm.niveau == "urgent"
            )
        ).all()
    except Exception:  # noqa: BLE001 - table du lot 4 absente
        session.rollback()
        return set()
    return {int(c["client_id"]) for liste in listes for c in (liste or [])}


def _alertes(session: Session, consultant_id: int) -> list[dict]:
    try:
        lignes = session.execute(
            select(AlerteOrm, LectureAlerteOrm.version_lue)
            .outerjoin(
                LectureAlerteOrm,
                (LectureAlerteOrm.alerte_id == AlerteOrm.id)
                & (LectureAlerteOrm.consultant_id == consultant_id),
            )
            .where(AlerteOrm.consultant_id == consultant_id)
            .order_by((AlerteOrm.niveau == "urgent").desc(), AlerteOrm.mis_a_jour_le.desc())
        ).all()
    except Exception:  # noqa: BLE001 - table du lot 4 absente
        session.rollback()
        return []
    return [_vue_alerte(a, lue is not None and lue >= a.version) for a, lue in lignes]


@routeur.get("")
def portefeuille(consultant: ConsultantDep, session: SessionDep) -> dict:
    """Clients, mesures et alertes du consultant connecté."""
    return _portefeuille(session, consultant.id, date.today())


@routeur.get("/clients/{client_id}")
def fiche_client(client_id: int, consultant: ConsultantDep, session: SessionDep) -> dict:
    """Un client : ses impacts chiffrés (avec la trace du calcul) et les actions proposées."""
    client = session.get(Client, client_id)
    if client is None or client.consultant_id != consultant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Client introuvable.")
    aujourd_hui = date.today()
    mesures = {m.id: m for m in _mesures_suivies(session)}
    impacts = _impacts(session, [client.id])
    dispositifs = sorted(
        set(
            session.scalars(
                select(ClientDispositif.dispositif).where(ClientDispositif.client_id == client.id)
            )
        )
    )
    vue = _vue_client(
        client,
        dispositifs,
        impacts,
        mesures,
        aujourd_hui,
        _seuils(session, consultant.id),
        _clients_urgents(session, consultant.id),
    )
    return {
        "client": vue,
        "impacts": [_vue_impact(session, i, mesures[i.mesure_id]) for i in impacts],
        "actions": _actions(session, client.id, consultant.id),
        # Test d'éligibilité fait à l'ajout du client (None pour les clients importés).
        "eligibilite": client.eligibilite,
    }


def _vue_impact(session: Session, impact: Impact, mesure: Mesure) -> dict:
    calculs = calculs_actuels(session, impact)
    actuel, reforme = calculs.get("loi_actuelle"), calculs.get("reforme")
    trace = actuel.trace if actuel else {}

    def etapes(calcul) -> list[dict]:
        return list((calcul.trace or {}).get("etapes", [])) if calcul else []

    return {
        "measureId": str(mesure.id),
        "title": _titre(mesure),
        "short": _reference(mesure),
        "stage": str(mesure.statut),
        "dispositif": str(mesure.dispositif),
        "parametre": mesure.parametre,
        "ancienneValeur": mesure.ancienne_valeur,
        "nouvelleValeur": mesure.nouvelle_valeur,
        "effective": _date_longue(mesure.date_entree_vigueur),
        "aideActuelle": _euros(impact.aide_exposee),
        "aideReforme": _euros(reforme.resultat if reforme else None),
        "ecart": _euros(impact.ecart),
        "statut": impact.statut_chiffrage,
        "motif": trace.get("motif"),
        "provisoire": bool(trace.get("provisoire")),
        "champsManquants": trace.get("champs_manquants", []),
        "traceActuelle": etapes(actuel),
        "traceReforme": etapes(reforme),
        "calculeLe": impact.calcule_le.isoformat() if impact.calcule_le else None,
    }


def _actions(session: Session, client_id: int, consultant_id: int) -> list[dict]:
    try:
        a_traiter = {
            a["id"]
            for a in depot.lister_actions(session, consultant_id, date.today())
            if a["client_id"] == client_id
        }
    except Exception:  # noqa: BLE001 - requête PostgreSQL (LATERAL) : toutes les actions
        session.rollback()
        a_traiter = None
    lignes = session.execute(
        select(ActionOrm, ActionTypeOrm.libelle, AlerteOrm.mesure_id)
        .join(ActionTypeOrm, ActionTypeOrm.code == ActionOrm.action_type)
        .join(AlerteOrm, AlerteOrm.id == ActionOrm.alerte_id)
        .where(ActionOrm.client_id == client_id, ActionOrm.consultant_id == consultant_id)
        .order_by(ActionOrm.score_priorite.desc(), ActionOrm.id)
    ).all()
    return [
        {
            "id": action.id,
            "type": action.action_type,
            "libelle": libelle,
            "texte": action.texte,
            "score": float(action.score_priorite),
            "echeance": action.echeance.isoformat() if action.echeance else None,
            "measureId": str(mesure_id),
            "aTraiter": a_traiter is None or action.id in a_traiter,
        }
        for action, libelle, mesure_id in lignes
    ]
