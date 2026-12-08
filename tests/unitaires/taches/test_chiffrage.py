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
    assert session.scalar(select(func.count()).select_from(Client)) == 6
    assert session.scalar(select(func.count()).select_from(Utilisateur)) == 3
    assert session.scalar(select(func.count()).select_from(Document)) == 0
    assert session.scalar(select(func.count()).select_from(Mesure)) == 0


def test_le_portefeuille_de_demo_a_un_seul_produit_leyton_par_client(session):
    """Six clients chez consultant1 : deux pour le CII, deux pour le CIR, deux pour la JEI."""
    from collections import Counter

    from leypilot.commun.modeles.client import ClientDispositif

    charger_demo(session, MOT_DE_PASSE, AUJOURD_HUI, avec_textes=False)
    clients = session.scalars(select(Client)).all()
    assert {c.consultant_id for c in clients} == {1}
    produits = {
        c.code: set(session.scalars(select(ClientDispositif.dispositif).filter_by(client_id=c.id)))
        for c in clients
    }
    assert all(len(p) == 1 for p in produits.values())
    assert Counter(p.pop() for p in produits.values()) == {"CII": 2, "CIR": 2, "JEI": 2}


def test_la_part_de_recherche_d_un_client_jei_seule_vient_de_sa_declaration_jei(session):
    from leypilot.calcul.clients import part_depenses_recherche

    charger_demo(session, MOT_DE_PASSE, AUJOURD_HUI, avec_textes=False)
    part = {
        code: part_depenses_recherche(session, session.scalar(select(Client).filter_by(code=code)))
        for code in ("CLI-NEBULA", "CLI-KAIRN", "CLI-HALCYON")
    }
    assert part == {"CLI-NEBULA": Decimal("0.22"), "CLI-KAIRN": Decimal("0.5"), "CLI-HALCYON": None}


def test_chaque_paire_de_clients_reagit_differemment_au_meme_texte(session):
    """Les exemples 05 (CIR 30 % → 25 %) et 06 (part de recherche JEI 20 % → 25 %)."""
    charger_demo(session, MOT_DE_PASSE, AUJOURD_HUI, avec_textes=False)
    for dispositif, parametre, avant, apres in [
        ("CIR", "taux", "30 %", "25 %"),
        ("JEI", "part_depenses_recherche", "20 %", "25 %"),
    ]:
        session.add(
            Mesure(
                dispositif=dispositif,
                parametre=parametre,
                article_vise="code général des impôts",
                ancienne_valeur=avant,
                nouvelle_valeur=apres,
                statut=StatutMesure.PROPOSEE,
                date_entree_vigueur=date(2027, 1, 1),
            )
        )
    session.flush()

    bilan = chiffrer_mesures(session, AUJOURD_HUI)

    assert bilan.erreurs == [] and bilan.ecartees == []
    ecarts = {
        session.get(Client, i.client_id).code: (i.statut_chiffrage, i.ecart)
        for i in session.scalars(select(Impact))
    }
    assert ecarts == {
        "CLI-HALCYON": ("ok", Decimal("45000.00")),
        "CLI-VECTORA": ("ok", Decimal("600000.00")),
        "CLI-NEBULA": ("ok", Decimal("120000.00")),  # 22 % < 25 % : perd le statut JEI
        "CLI-KAIRN": ("ok", Decimal("0.00")),  # 50 % : pas touchée
    }
