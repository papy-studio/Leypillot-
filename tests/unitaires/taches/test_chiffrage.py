"""Chaîne de nuit P1 → P2 → P3 sur le fil rouge, avec les données de démonstration."""

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select

from leypilot.commun.modeles.calcul import Calcul, Impact
from leypilot.commun.modeles.client import Client
from leypilot.commun.modeles.mesure import Mesure
from leypilot.mesure.schemas import StatutMesure
from leypilot.taches.chiffrage import chiffrer_mesures
from leypilot.taches.demo import charger_demo, documents_demo
from leypilot.taches.suivi_mesures import suivre_mesures

AUJOURD_HUI = date(2026, 12, 6)
MOT_DE_PASSE = "motdepasse-demo-123"


def _nuit(session):
    charger_demo(session, MOT_DE_PASSE, AUJOURD_HUI)
    suivi = suivre_mesures(session, AUJOURD_HUI)
    assert suivi.erreurs == []
    return chiffrer_mesures(session, AUJOURD_HUI)


def test_les_documents_de_demo_sont_dates_par_rapport_a_aujourd_hui():
    amendement, texte_adopte = documents_demo(AUJOURD_HUI)
    assert amendement.date_document and texte_adopte.date_document
    assert amendement.date_document < texte_adopte.date_document <= AUJOURD_HUI
    assert "1er janvier 2027" in texte_adopte.texte
    assert "fictif" in (amendement.titre or "") and texte_adopte.etape == "adoption"


def test_le_client_b_perd_40_000_euros(session):
    """Taux du CII en vigueur (20 %, lu dans la loi) ramené à 10 % : 80 000 € → 40 000 €."""
    bilan = _nuit(session)

    assert bilan.erreurs == [] and bilan.ecartees == []
    mesure = session.scalar(select(Mesure))
    assert mesure.statut == StatutMesure.VOTEE
    assert mesure.date_entree_vigueur == date(2027, 1, 1)
    client_b = session.scalar(select(Client).where(Client.code == "CLI-B"))
    impact = session.scalar(select(Impact).where(Impact.client_id == client_b.id))
    assert (impact.aide_exposee, impact.ecart) == (Decimal("80000.00"), Decimal("40000.00"))
    assert impact.statut_chiffrage == "ok"
    assert bilan.mesures == 1 and bilan.impacts >= 1


def test_la_nuit_suivante_ne_refait_pas_les_calculs(session):
    _nuit(session)
    calculs = session.scalar(select(func.count()).select_from(Calcul))

    chiffrer_mesures(session, AUJOURD_HUI)
    charger_demo(session, MOT_DE_PASSE, AUJOURD_HUI)  # relancer la démo : aucun doublon

    assert session.scalar(select(func.count()).select_from(Calcul)) == calculs
    assert session.scalar(select(func.count()).select_from(Mesure)) == 1


def test_une_mesure_sans_valeur_lisible_est_ecartee_avec_son_motif(session):
    mesure = Mesure(
        dispositif="CII",
        parametre="taux",
        article_vise="article 244 quater B du code général des impôts",
        ancienne_valeur="le taux actuel",
        nouvelle_valeur="un taux réduit",
        statut=StatutMesure.PROPOSEE,
        date_entree_vigueur=date(2027, 1, 1),
    )
    session.add(mesure)
    session.flush()

    bilan = chiffrer_mesures(session, AUJOURD_HUI)

    assert bilan.mesures == 0
    assert bilan.ecartees == [
        (mesure.id, "valeurs non numériques ('le taux actuel' → 'un taux réduit')")
    ]


def test_demo_sans_textes_charge_comptes_et_clients_seulement(session):
    """Base de départ de la démonstration avec source-demo : les textes viendront du site."""
    from leypilot.commun.modeles.collecte import Document
    from leypilot.commun.modeles.plateforme import Utilisateur

    charger_demo(session, MOT_DE_PASSE, AUJOURD_HUI, avec_textes=False)
    assert session.scalar(select(func.count()).select_from(Client)) == 24
    assert session.scalar(select(func.count()).select_from(Utilisateur)) == 3
    assert session.scalar(select(func.count()).select_from(Document)) == 0
    assert session.scalar(select(func.count()).select_from(Mesure)) == 0
