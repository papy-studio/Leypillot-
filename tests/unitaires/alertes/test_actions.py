"""G4 : actions proposées pour chaque client d'une alerte."""

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from leypilot.alertes.actions import ActionProposee, choisir_actions, proposer_actions, rediger
from leypilot.commun.modeles.alertes import ActionOrm, ActionTypeOrm, AlerteOrm
from leypilot.commun.modeles.mesure import Mesure

CLIENT_B = {
    "client_id": 1,
    "raison_sociale": "Client B",
    "aide_exposee_eur": "120000",
    "ecart_eur": "40000",
    "profil_complet": True,
}


def types(actions):
    return [a.action_type for a in actions]


def test_a5_aucune_action_sur_une_mesure_seulement_proposee():
    assert choisir_actions("taux", "proposee", 26, CLIENT_B) == []


def test_baisse_de_taux_votee_avant_l_entree_en_vigueur():
    assert types(choisir_actions("taux", "votee", 26, CLIENT_B)) == [
        "anticiper_depenses",
        "prevenir_client",
    ]


def test_apres_l_entree_en_vigueur_il_reste_a_prevenir_le_client():
    assert types(choisir_actions("taux", "appliquee", -3, CLIENT_B)) == ["prevenir_client"]


def test_profil_incomplet_d_abord_completer_le_profil():
    client = {**CLIENT_B, "ecart_eur": None, "profil_complet": False}
    assert types(choisir_actions("taux", "votee", 26, client)) == ["mettre_a_jour_profil"]


def test_changement_de_condition_verifier_l_eligibilite():
    client = {**CLIENT_B, "ecart_eur": "0"}
    assert types(choisir_actions("seuil_effectif_pme", "publiee", 40, client)) == [
        "verifier_eligibilite"
    ]


def test_le_texte_reprend_les_chiffres_du_moteur():
    gabarit = (
        "Informer {client} de la modification du {dispositif} : {montant} € en jeu, "
        "dans {delai} jours."
    )
    action = ActionProposee(1, "prevenir_client", Decimal("40000"), 26)
    assert rediger(gabarit, "Client B", "CII", action) == (
        "Informer Client B de la modification du CII : 40 000 € en jeu, dans 26 jours."
    )


def test_proposer_actions_une_seule_fois_par_alerte_client_et_type(session):
    session.add_all(
        [
            ActionTypeOrm(
                code="prevenir_client",
                libelle="Prévenir le client",
                declencheur="mesure votée",
                gabarit="Informer {client} ({dispositif}) : {montant} €, {delai} jours.",
                priorite_defaut=60,
                actif=True,
            ),
            ActionTypeOrm(
                code="anticiper_depenses",
                libelle="Avancer les dépenses éligibles",
                declencheur="baisse de taux",
                gabarit="Avancer les dépenses de {client} ({delai} jours).",
                priorite_defaut=80,
                actif=True,
            ),
        ]
    )
    mesure = Mesure(
        dispositif="CII",
        parametre="taux",
        article_vise="article 244 quater B",
        statut="votee",
        date_entree_vigueur=date(2027, 1, 1),
    )
    session.add(mesure)
    session.flush()
    alerte = AlerteOrm(
        consultant_id=1,
        mesure_id=mesure.id,
        phase="impact",
        niveau="urgent",
        score=Decimal("72.42"),
        statut_mesure="votee",
        aide_exposee_eur=Decimal("120000"),
        ecart_eur=Decimal("40000"),
        nb_clients=1,
        clients_concernes=[CLIENT_B],
        jours_restants=26,
        titre="CII · taux : 30 % → 20 % (votée)",
        detail_score={},
    )
    session.add(alerte)
    session.flush()

    premieres = proposer_actions(session, [alerte.id], date(2026, 12, 6))
    deuxiemes = proposer_actions(session, [alerte.id], date(2026, 12, 7))

    assert len(premieres) == 2 and deuxiemes == []
    actions = session.scalars(select(ActionOrm).order_by(ActionOrm.score_priorite.desc())).all()
    assert [a.action_type for a in actions] == ["anticiper_depenses", "prevenir_client"]
    assert actions[0].echeance == date(2027, 1, 1)
    assert actions[0].score_priorite == Decimal("76.21")
    assert actions[1].texte == "Informer Client B (CII) : 40 000 €, 26 jours."
