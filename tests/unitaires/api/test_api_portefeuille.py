"""/api/portefeuille : ce que l'interface affiche en mode connecté (lots 2, 3 et 4)."""

from datetime import date, timedelta
from decimal import Decimal

from leypilot.calcul.clients import charger_clients_fictifs
from leypilot.collecte import depot
from leypilot.collecte.completude import Rapport
from leypilot.collecte.sources.base import Collecte, Source
from leypilot.commun.modeles.alertes import ActionOrm, ActionTypeOrm, AlerteOrm
from leypilot.commun.modeles.client import Client
from leypilot.taches.chiffrage import chiffrer_mesures
from leypilot.taches.demo import documents_demo
from leypilot.taches.suivi_mesures import suivre_mesures


def preparer(base) -> tuple[Client, AlerteOrm]:
    """Sarah (identifiant 1) suit le client B : mesure votée, chiffrée, alerte et action."""
    aujourd_hui = date.today()
    charger_clients_fictifs(base)
    documents = documents_demo(aujourd_hui)
    depot.enregistrer_collecte(
        base, Collecte(Source.AN, "test", documents, Rapport(2, 2, []), len(documents))
    )
    suivre_mesures(base, aujourd_hui)
    chiffrer_mesures(base, aujourd_hui)
    client_b = base.query(Client).filter_by(code="CLI-B").one()
    alerte = AlerteOrm(
        consultant_id=1,
        mesure_id=1,
        phase="impact",
        niveau="urgent",
        score=Decimal("72"),
        statut_mesure="votee",
        aide_exposee_eur=Decimal("120000"),
        ecart_eur=Decimal("40000"),
        nb_clients=1,
        clients_concernes=[
            {
                "client_id": client_b.id,
                "raison_sociale": client_b.raison_sociale,
                "ecart_eur": "40000",
            }
        ],
        jours_restants=(date(aujourd_hui.year + 1, 1, 1) - aujourd_hui).days,
        titre="CII · taux : 30 % → 20 % (votée)",
        detail_score={},
    )
    base.add_all(
        [
            alerte,
            ActionTypeOrm(
                code="prevenir_client",
                libelle="Prévenir le client",
                declencheur="mesure votée",
                gabarit="…",
                priorite_defaut=60,
                actif=True,
            ),
        ]
    )
    base.flush()
    base.add(
        ActionOrm(
            alerte_id=alerte.id,
            client_id=client_b.id,
            consultant_id=1,
            action_type="prevenir_client",
            texte="Informer Client B de la modification du CII.",
            score_priorite=Decimal("66"),
            echeance=aujourd_hui + timedelta(days=20),
        )
    )
    base.commit()
    return client_b, alerte


def test_portefeuille_du_consultant(client, entetes, base):
    client_b, alerte = preparer(base)

    reponse = client.get("/api/portefeuille", headers=entetes)

    assert reponse.status_code == 200, reponse.text
    donnees = reponse.json()
    assert donnees["thresholds"] == {"amount": 50000.0, "weeks": 8}
    clients = {c["id"]: c for c in donnees["clients"]}
    assert len(clients) == base.query(Client).filter_by(consultant_id=1).count()  # Sarah seule
    b = clients[str(client_b.id)]
    assert (b["atStake"], b["priority"], b["tag"], b["initials"]) == (
        40000.0,
        "urgent",
        "Client B",
        "CB",
    )
    [mesure] = donnees["measures"]
    assert (mesure["title"], mesure["stage"], mesure["validated"]) == (
        "Taux du CII : 30 % → 20 %",
        "votee",
        True,
    )
    assert mesure["impact"] < 0 and mesure["effective"].startswith("1er janvier")
    [vue] = donnees["alerts"]
    assert (vue["id"], vue["clientId"], vue["status"], vue["amount"]) == (
        str(alerte.id),
        str(client_b.id),
        "urgentes",
        -40000.0,
    )


def test_fiche_du_client_b_avec_trace_et_actions(client, entetes, base):
    client_b, _ = preparer(base)

    fiche = client.get(f"/api/portefeuille/clients/{client_b.id}", headers=entetes).json()

    [impact] = fiche["impacts"]
    assert (impact["aideActuelle"], impact["aideReforme"], impact["ecart"]) == (
        120000.0,
        80000.0,
        40000.0,
    )
    assert [e["libelle"] for e in impact["traceReforme"]][-1] == "Crédit d'impôt innovation"
    [action] = fiche["actions"]
    assert (action["type"], action["libelle"], action["aTraiter"]) == (
        "prevenir_client",
        "Prévenir le client",
        True,
    )


def test_un_consultant_ne_voit_pas_le_client_d_un_autre(client, entetes, base):
    preparer(base)
    autre = base.query(Client).filter(Client.consultant_id != 1).first()

    assert client.get(f"/api/portefeuille/clients/{autre.id}", headers=entetes).status_code == 404
    assert client.get("/api/portefeuille").status_code == 401
