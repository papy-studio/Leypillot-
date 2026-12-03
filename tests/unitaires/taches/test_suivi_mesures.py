"""Tâche de nuit du lot 2 : de la collecte (lot 1) aux mesures suivies."""

from datetime import date
from typing import cast

from sqlalchemy import select

from leypilot.collecte import depot
from leypilot.collecte.completude import Rapport
from leypilot.collecte.sources.assemblee import etape_depuis_sort
from leypilot.collecte.sources.base import Collecte, DocumentBrut, Source, TypeTexte
from leypilot.collecte.textes import normaliser
from leypilot.commun.modeles.mesure import Mesure, VersionMesure
from leypilot.mesure.schemas import StatutMesure
from leypilot.mesure.suivi import SuiviMesures
from leypilot.taches.collecte import (
    SessionFactory,
    creer_planificateur_collecte,
    executer_collectes,
)
from leypilot.taches.suivi_mesures import dernier_changement_traite, suivre_mesures

TEXTE = (
    "I. – Au premier alinéa du k du II de l'article 244 quater B du code général des impôts, "
    "le taux : « 30 % » est remplacé par le taux : « 20 % ». "
    "II. – Le I s'applique aux dépenses exposées à compter du 1er janvier 2026."
)


def _amendement(sort: str | None, jour: date, numero: str = "I-2211") -> DocumentBrut:
    return DocumentBrut(
        source=Source.AN,
        identifiant=f"AMANR5L17PO59048B0324P0D1N00{numero[-4:]}",
        nature="AMENDEMENT",
        type_texte=TypeTexte.AMENDEMENT,
        titre=f"Amendement n° {numero}",
        date_document=jour,
        url_officielle="https://www.assemblee-nationale.fr/",
        texte=normaliser(TEXTE),
        etat={"sort": sort},
        numero_amendement=numero,
        etape=etape_depuis_sort(sort),
    )


def _collecter(session, *documents: DocumentBrut) -> None:
    rapport = Rapport(len(documents), len(documents), [])
    depot.enregistrer_collecte(
        session, Collecte(Source.AN, "test", list(documents), rapport, len(documents))
    )


def test_la_nuit_transforme_les_changements_collectes_en_mesure(session):
    _collecter(session, _amendement(None, date(2025, 10, 20)))

    bilan = suivre_mesures(session, date(2025, 10, 21))

    assert bilan.erreurs == []
    assert bilan.traites == 1 and len(bilan.nouvelles_mesures) == 1
    mesure = session.get(Mesure, bilan.nouvelles_mesures[0])
    assert mesure.dispositif == "CII"
    assert (mesure.ancienne_valeur, mesure.nouvelle_valeur) == ("30 %", "20 %")
    assert mesure.statut == StatutMesure.PROPOSEE
    assert mesure.resumes, "S3 : chaque mesure a son résumé"


def test_la_nuit_suivante_reprend_apres_le_dernier_changement(session):
    _collecter(session, _amendement(None, date(2025, 10, 20)))
    premiere = suivre_mesures(session, date(2025, 10, 21))
    deja = dernier_changement_traite(session)
    assert deja > 0

    # Rien de neuf : rien n'est retraité (pas de doublon dans version_mesure).
    assert suivre_mesures(session, date(2025, 10, 22)).traites == 0

    # L'amendement est adopté : rattaché à la même mesure, qui reste « proposée »
    # (un amendement adopté n'est pas un texte voté).
    _collecter(session, _amendement("Adopté", date(2025, 10, 25)))
    nuit = suivre_mesures(session, date(2025, 10, 26))
    assert nuit.traites == 1 and nuit.nouvelles_mesures == []
    assert nuit.mesures_modifiees == premiere.nouvelles_mesures
    mesure = session.get(Mesure, premiere.nouvelles_mesures[0])
    assert mesure.statut == StatutMesure.PROPOSEE
    evenements = session.scalars(
        select(VersionMesure.evenement).where(VersionMesure.mesure_id == mesure.id)
    ).all()
    assert evenements == ["depot", "adoption_amendement"]


def test_un_changement_en_echec_n_empeche_pas_les_autres(session):
    _collecter(
        session,
        _amendement(None, date(2025, 10, 20), "I-2211"),
        _amendement(None, date(2025, 10, 21), "I-3300"),
    )

    class SuiviFragile(SuiviMesures):
        appels = 0

        def traiter(self, changement, **options):
            SuiviFragile.appels += 1
            if SuiviFragile.appels == 1:
                raise RuntimeError("panne simulée")
            return super().traiter(changement, **options)

    bilan = suivre_mesures(session, date(2025, 10, 22), SuiviFragile(session))

    assert bilan.traites == 1
    assert len(bilan.erreurs) == 1 and "panne simulée" in bilan.erreurs[0]
    assert session.query(Mesure).count() == 1


def test_les_entrees_en_vigueur_passent_chaque_nuit(session):
    mesure = Mesure(
        dispositif="CII",
        parametre="taux",
        article_vise="article 244 quater B du code général des impôts",
        statut=StatutMesure.PUBLIEE,
        date_entree_vigueur=date(2026, 1, 1),
        nature_date="certaine",
    )
    session.add(mesure)
    session.flush()

    assert suivre_mesures(session, date(2025, 12, 31)).appliquees == []
    assert suivre_mesures(session, date(2026, 1, 1)).appliquees == [mesure.id]
    assert mesure.statut == StatutMesure.APPLIQUEE


def test_le_lot_2_tourne_apres_le_commit_de_la_collecte():
    ordre: list[str] = []

    class SessionTest:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def commit(self):
            ordre.append("commit collecte")

    def lot2_en_panne(_fabrique):
        ordre.append("lot 2")
        raise RuntimeError("le lot 2 échoue")

    executer_collectes(
        cast(SessionFactory, lambda: SessionTest()),
        ["jorf"],
        "Europe/Paris",
        lambda *_: ordre.append("collecte"),
        ensuite=(lot2_en_panne, lambda _f: ordre.append("lot 3")),
    )

    # La collecte est validée avant, et une tâche en échec n'arrête pas la suivante.
    assert ordre == ["collecte", "commit collecte", "lot 2", "lot 3"]


def test_le_planificateur_transmet_les_taches_suivantes():
    def tache(_fabrique):
        return None

    planificateur = creer_planificateur_collecte(
        cast(SessionFactory, lambda: None), [object()], budget_examen=True, ensuite=(tache,)
    )
    for travail in planificateur.get_jobs():
        assert travail.kwargs == {"ensuite": (tache,)}
