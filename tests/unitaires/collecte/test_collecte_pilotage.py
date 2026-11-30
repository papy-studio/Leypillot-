"""Deuxième revue de P2 : table cible relue en base, sources en erreur, indicateurs,
corrections humaines."""

from collections.abc import Iterator
from datetime import UTC, date, datetime

import pytest
from aide_collecte import fabriquer_archive_jorf, lire_corpus
from sqlalchemy import select

from leypilot.collecte import depot
from leypilot.collecte.cibles import CGI, dans_perimetre, est_cible
from leypilot.collecte.completude import Rapport
from leypilot.collecte.corrections import CorrectionRefusee, corriger_changement
from leypilot.collecte.indicateurs import taux_faux_positifs, taux_textes_manques
from leypilot.collecte.schemas import Methode, Operation, Statut
from leypilot.collecte.sources import jorf
from leypilot.collecte.sources.base import Collecte, DocumentBrut, Source, TypeTexte
from leypilot.collecte.tache_nuit import RIEN_RENVOYE, executer_connecteur
from leypilot.collecte.textes import normaliser
from leypilot.commun.modeles.collecte import ChangementExtrait, Cible, ExecutionCollecte

HIER = date(2026, 11, 29)
DEBUT, FIN = datetime(2000, 1, 1, tzinfo=UTC), datetime(2100, 1, 1, tzinfo=UTC)


def _document(texte: str, identifiant: str = "JORFTEXT-TEST") -> DocumentBrut:
    return DocumentBrut(
        source=Source.JORF,
        identifiant=identifiant,
        nature="LOI",
        type_texte=TypeTexte.LOI,
        titre=None,
        date_document=date(2025, 2, 15),
        url_officielle="https://www.legifrance.gouv.fr/",
        texte=normaliser(texte),
    )


class Faux:
    """Connecteur de test : renvoie les collectes données, ou lève l'erreur donnée."""

    source = Source.JORF

    def __init__(self, *collectes: Collecte, erreur: Exception | None = None) -> None:
        self.collectes, self.erreur = collectes, erreur

    def recuperer(self, depuis: date) -> Iterator[Collecte]:
        yield from self.collectes
        if self.erreur:
            raise self.erreur


def _collecte(*documents: DocumentBrut, rapport: Rapport | None = None) -> Collecte:
    return Collecte(Source.JORF, "test", list(documents), rapport or Rapport(1, 1), len(documents))


# ------------------------------------------------------------------ 2. source en erreur


def test_une_source_en_erreur_laisse_une_execution_echec(session):
    bilan = executer_connecteur(session, Faux(erreur=ConnectionError("site indisponible")), HIER)
    (execution,) = session.scalars(select(ExecutionCollecte)).all()
    assert execution.statut == "echec"
    assert execution.message == "ConnectionError : site indisponible"
    assert bilan.erreur == execution.message


def test_une_erreur_apres_un_fichier_garde_le_fichier(session):
    texte = lire_corpus("lf2025.txt")
    bilan = executer_connecteur(
        session, Faux(_collecte(_document(texte)), erreur=OSError("archive corrompue")), HIER
    )
    statuts = [e.statut for e in session.scalars(select(ExecutionCollecte))]
    assert statuts == ["ok", "echec"]
    assert len(bilan.resultats) == 1 and bilan.resultats[0].changements


def test_une_source_qui_ne_renvoie_rien_est_signalee(session):
    executer_connecteur(session, Faux(), HIER)
    (execution,) = session.scalars(select(ExecutionCollecte)).all()
    assert execution.statut == "ecart"
    assert execution.ecarts == [f"{RIEN_RENVOYE} depuis le {HIER}"]


# ------------------------------------------------------------------ 3. table cible en base


def test_la_table_cible_en_base_fait_foi(session):
    depot.charger_cibles(session)
    session.add_all(
        [
            Cible(
                type_cible="article",
                dispositif="CIR",
                code=CGI,
                article="244 quater B bis",
                niveau="connexe",
            ),
            Cible(
                type_cible="mot_cle",
                dispositif="CIR",
                motif=r"cr[ée]dit d'imp[ôo]t collection",
                niveau="connexe",
            ),
        ]
    )
    session.flush()
    assert not est_cible(CGI, "244 quater B bis")  # table du code : pas cet article

    texte = lire_corpus("lf2025_art77.txt")
    bilan = executer_connecteur(session, Faux(_collecte(_document(texte))), HIER)
    lignes = [session.get(ChangementExtrait, i) for i in bilan.resultats[0].changements]
    bis = [ligne for ligne in lignes if ligne and ligne.article == "244 quater B bis"]
    assert bis and bis[0].dispositif == "CIR"  # rattaché grâce à la ligne ajoutée en base

    table = depot.lire_table_cible(session)
    assert table is not None
    from leypilot.collecte.cibles import utiliser_table

    with utiliser_table(table):
        assert dans_perimetre("Le crédit d'impôt collection est prorogé.")
    assert not dans_perimetre("Le crédit d'impôt collection est prorogé.")


def test_une_cible_perimee_n_est_plus_lue(session):
    depot.charger_cibles(session)
    for ligne in session.scalars(select(Cible).where(Cible.article == "1383 D")):
        ligne.valide_au = date(2020, 1, 1)
    session.flush()
    table = depot.lire_table_cible(session, date(2026, 11, 30))
    assert table is not None and (CGI, "1383 D") not in table.articles
    assert depot.lire_table_cible(session, date(2019, 1, 1)) is not None


# ------------------------------------------------------------------ 4. indicateurs


def test_taux_de_textes_manques(session, tmp_path):
    archive = fabriquer_archive_jorf(tmp_path, oublier_decret=True)
    executer_connecteur(session, Faux(jorf.lire_fichier(archive)), HIER)
    executer_connecteur(session, Faux(erreur=TimeoutError("délai dépassé")), HIER)
    resultat = taux_textes_manques(session, DEBUT, FIN)
    assert (resultat.manques.numerateur, resultat.manques.denominateur) == (1, 2)
    assert resultat.manques.taux == 0.5 and resultat.passages_en_echec == 1


def test_taux_de_faux_positifs(session):
    utile = _document(lire_corpus("lf2025.txt"), "UTILE")
    inutile = _document(
        "Article 1\nLe crédit d'impôt recherche est cité sans être modifié.", "INUTILE"
    )
    depot.enregistrer_collecte(session, _collecte(utile, inutile))
    indicateur = taux_faux_positifs(session, DEBUT, FIN)
    assert (indicateur.numerateur, indicateur.denominateur) == (1, 2)


# ------------------------------------------------------------------ 5. corrections


@pytest.fixture
def a_revoir(session) -> ChangementExtrait:
    texte = lire_corpus("senat_I-1521.txt")
    resultat = depot.enregistrer_collecte(session, _collecte(_document(texte)))
    for identifiant in resultat.changements:
        ligne = session.get(ChangementExtrait, identifiant)
        if ligne and ligne.operation == Operation.NON_RECONNUE:
            return ligne
    raise AssertionError("ligne non reconnue attendue")


def test_une_correction_cree_une_nouvelle_ligne_que_le_lot_2_recoit(session, a_revoir):
    dernier_traite = max((d["identifiant"] for _, d in depot.pour_lot2(session).paires), default=0)
    assert a_revoir.id in dict(depot.pour_lot2(session).retenus)

    corrige = corriger_changement(
        session,
        a_revoir.id,
        "Jay",
        passage="Le taux de 30 % mentionné à la deuxième phrase du I",
        objet="le taux",
        ancienne_valeur="30 %",
    )
    assert corrige.id > a_revoir.id and corrige.remplace_id == a_revoir.id
    assert (corrige.methode, corrige.statut, corrige.corrige_par) == (
        Methode.HUMAIN,
        Statut.OK,
        "Jay",
    )
    assert a_revoir.statut == Statut.A_REVOIR  # la ligne d'origine ne bouge pas

    livraison = depot.pour_lot2(session, dernier_traite)
    assert [d["identifiant"] for _, d in livraison.paires] == [corrige.id]
    assert dict(livraison.retenus)[a_revoir.id].startswith("remplacé par une correction")


def test_une_correction_invente_rien(session, a_revoir):
    with pytest.raises(CorrectionRefusee, match="absente du passage"):
        corriger_changement(session, a_revoir.id, "Jay", nouvelle_valeur="35 %")
    with pytest.raises(CorrectionRefusee, match="mot pour mot"):
        corriger_changement(session, a_revoir.id, "Jay", passage="texte qui n'existe pas")
    with pytest.raises(CorrectionRefusee, match="non corrigeables"):
        corriger_changement(session, a_revoir.id, "Jay", statut="ok")
    assert (
        session.scalars(
            select(ChangementExtrait).where(ChangementExtrait.remplace_id.is_not(None))
        ).all()
        == []
    )
