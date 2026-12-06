"""Fil rouge client B, étape lot 4.

CII de 30 % à 20 %, 400 000 € de dépenses, aide exposée 120 000 €, écart 40 000 € (chiffré par P3
dans la table ``impact``), entrée en vigueur dans six semaines (42 jours), texte voté.
Attendu : le consultant de B reçoit UNE alerte URGENTE qui cite B et ses 40 000 € en jeu ;
aucun autre consultant ne voit B ; la notification pousse « 40 000 € » et « 6 semaines ».
"""

from datetime import date, timedelta
from decimal import Decimal

from leypilot.alertes import notifier
from leypilot.alertes.generateur import generer_alertes
from leypilot.alertes.modeles import ExpositionClient, MesureEntrante, ParametresConsultant

AUJ = date(2026, 11, 28)
MESURE_CII = MesureEntrante(
    id=101,
    dispositif="CII",
    parametre="taux",
    ancienne_valeur="30 %",
    nouvelle_valeur="20 %",
    statut="votee",
    date_entree_vigueur=AUJ + timedelta(days=42),
    date_certaine=True,
    resume="Le taux du crédit d'impôt innovation passe de 30 % à 20 %.",
)
MESURE_CIR_DEPOSEE = MesureEntrante(
    id=102,
    dispositif="CIR",
    parametre="plafond_depenses",
    ancienne_valeur=100000000,
    nouvelle_valeur=80000000,
    statut="proposee",
    date_entree_vigueur=AUJ + timedelta(days=400),
)

# impacts tels que P3 les écrit : B (consultant 1), un autre client du même consultant,
# un client du consultant 2
IMPACTS = [
    ExpositionClient(
        consultant_id=1,
        mesure_id=101,
        client_id=1,
        raison_sociale="Client B — Atelier Boréal SAS",
        aide_exposee_eur=Decimal("120000"),
        ecart_eur=Decimal("40000"),
    ),
    ExpositionClient(
        consultant_id=1,
        mesure_id=101,
        client_id=4,
        raison_sociale="Client D",
        aide_exposee_eur=Decimal("30000"),
        ecart_eur=Decimal("10000"),
    ),
    ExpositionClient(
        consultant_id=2,
        mesure_id=101,
        client_id=9,
        raison_sociale="Client I",
        aide_exposee_eur=Decimal("20000"),
        ecart_eur=Decimal("6000"),
    ),
    ExpositionClient(
        consultant_id=1,
        mesure_id=102,
        client_id=1,
        raison_sociale="Client B — Atelier Boréal SAS",
        aide_exposee_eur=Decimal("5000"),
    ),
]
PARAMS = {c: ParametresConsultant(consultant_id=c) for c in (1, 2, 3)}


def _alertes():
    return generer_alertes([MESURE_CII, MESURE_CIR_DEPOSEE], IMPACTS, PARAMS, AUJ).alertes


def test_client_b_alerte_urgente_chez_son_consultant():
    a = next(x for x in _alertes() if x.mesure_id == 101 and x.consultant_id == 1)
    assert a.niveau == "urgent"
    assert a.jours_restants == 42
    b = next(c for c in a.clients_concernes if c.client_id == 1)
    assert b.aide_exposee_eur == Decimal("120000") and b.ecart_eur == Decimal("40000")
    assert a.score >= PARAMS[1].seuil_score


def test_client_b_invisible_des_autres_consultants():
    for a in _alertes():
        if a.consultant_id != 1:
            assert all(c.client_id != 1 for c in a.clients_concernes)


def test_projet_depose_sous_le_seuil_par_defaut_n_alerte_pas():
    assert not any(a.mesure_id == 102 for a in _alertes())


def test_notification_du_client_b_40000_euros_six_semaines():
    a = next(x for x in _alertes() if x.mesure_id == 101 and x.consultant_id == 1)
    el = notifier.vers_element(7, a)
    client, montant = notifier.client_principal(el["clients_concernes"])
    assert client is not None and client.startswith("Client B")
    assert montant == 40000.0
    assert notifier.semaines_restantes(el["jours_restants"]) == 6
