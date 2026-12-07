"""source-demo : le site de démonstration lu comme une source réglementaire."""

import io
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import leypilot.commun.modeles  # noqa: F401  (enregistre toutes les tables)
from leypilot.collecte.sources.base import Source, TypeTexte
from leypilot.collecte.sources.source_demo import (
    ConnecteurSourceDemo,
    EntreeFlux,
    FormatNonLu,
    document_demo,
    separer_entete,
    texte_du_fichier,
)
from leypilot.commun.base import Base
from leypilot.commun.modeles.collecte import Document, ExecutionCollecte
from leypilot.taches.source_demo import Surveillance

EXEMPLES = Path(__file__).parents[3] / "source_demo" / "exemples"


@pytest.fixture
def fabrique_sessions():
    moteur = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(moteur)
    yield sessionmaker(bind=moteur, expire_on_commit=False)
    moteur.dispose()


def entree(nom="amendement.txt", numero="0001"):
    return EntreeFlux(
        id=numero,
        nom=nom,
        url=f"http://demo/documents/{numero}/{nom}",
        publie_le=datetime(2026, 12, 7, 9, 30, tzinfo=UTC),
        empreinte=numero * 16,
    )


# ------------------------------------------------------------------ nature du document


def test_l_entete_dit_la_nature_le_numero_et_le_sort():
    texte = (EXEMPLES / "02_amendement_CII_adopte.txt").read_text(encoding="utf-8")
    document = document_demo(entree(), texte)

    assert document.source == Source.DEMO
    assert document.type_texte == TypeTexte.AMENDEMENT
    assert document.numero_amendement == "I-2001"
    assert document.etape == "adoption"
    assert document.identifiant == "DEMO-AMENDEMENT-I-2001"
    assert document.dossier_legislatif == "PLF 2027"
    assert document.date_document.isoformat() == "2026-12-07"
    assert not document.texte.startswith("Type")  # l'en-tête ne fait pas partie du texte
    assert "le taux : « 20 % » est remplacé par le taux : « 10 % »" in document.texte


def test_deux_depots_du_meme_amendement_sont_deux_versions_du_meme_document():
    depose = document_demo(entree(), (EXEMPLES / "01_amendement_CII_depose.txt").read_text())
    adopte = document_demo(
        entree("autre_nom.txt", "0002"), (EXEMPLES / "02_amendement_CII_adopte.txt").read_text()
    )
    assert depose.identifiant == adopte.identifiant
    assert (depose.etape, adopte.etape) == (None, "adoption")
    assert depose.empreinte_texte == adopte.empreinte_texte
    assert depose.empreinte_etat != adopte.empreinte_etat


def test_sans_en_tete_la_nature_est_devinee():
    loi = document_demo(
        entree("loi.txt"),
        "LOI n° 2026-1999 du 29 décembre 2026 de finances pour 2027\nArticle 27\nI. – …",
    )
    adopte = document_demo(
        entree("ta.txt"), "PROJET DE LOI DE FINANCES POUR 2027, TEXTE ADOPTÉ\nArticle 27"
    )
    amendement = document_demo(entree("a.txt"), "AMENDEMENT N° CF-12\nprésenté par …")
    assert (loi.type_texte, loi.identifiant) == (TypeTexte.LOI, "DEMO-LOI-2026-1999")
    assert (adopte.type_texte, adopte.etape) == (TypeTexte.TEXTE_ADOPTE, "adoption")
    assert (amendement.type_texte, amendement.numero_amendement) == (TypeTexte.AMENDEMENT, "CF-12")


def test_une_premiere_ligne_qui_n_est_pas_un_en_tete_reste_dans_le_texte():
    entete, corps = separer_entete("Article 27 : dispositions fiscales\nI. – …")
    assert entete == {} and corps.startswith("Article 27")


def test_date_de_l_en_tete():
    document = document_demo(entree(), "Type : loi\nDate : 29/12/2026\n\nLOI n° 2026-1")
    assert document.date_document.isoformat() == "2026-12-29"


# ------------------------------------------------------------------ formats


def test_lire_un_docx_sans_bibliotheque_externe():
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as archive:
        archive.writestr(
            "word/document.xml",
            "<w:document><w:body><w:p><w:r><w:t>AMENDEMENT N° I-9</w:t></w:r></w:p>"
            '<w:p><w:r><w:t xml:space="preserve">le taux : « 20 % » </w:t></w:r>'
            "<w:r><w:t>est remplacé</w:t></w:r></w:p></w:body></w:document>",
        )
    assert texte_du_fichier("a.docx", tampon.getvalue()) == (
        "AMENDEMENT N° I-9\nle taux : « 20 % » est remplacé"
    )


def test_lire_un_html_et_refuser_un_format_inconnu():
    assert "Article 1" in texte_du_fichier("a.html", b"<p>Article 1</p><p>I. &ndash;</p>")
    with pytest.raises(FormatNonLu):
        texte_du_fichier("a.xlsx", b"...")


# ------------------------------------------------------------------ site et connecteur


@pytest.fixture
def site(tmp_path, monkeypatch):
    """Le vrai site source-demo, dans un dossier temporaire."""
    import source_demo.app as module

    monkeypatch.setattr(module, "DOSSIER", tmp_path)
    monkeypatch.setattr(module, "INDEX", tmp_path / "index.json")
    return TestClient(module.app)


def connecteur(site, tmp_path) -> ConnecteurSourceDemo:
    transport = httpx.MockTransport(lambda requete: _relayer(site, requete))
    return ConnecteurSourceDemo(
        "http://demo", tmp_path / "bruts", httpx.Client(transport=transport)
    )


def _relayer(site, requete: httpx.Request) -> httpx.Response:
    reponse = site.get(requete.url.raw_path.decode(), headers=dict(requete.headers))
    return httpx.Response(reponse.status_code, headers=reponse.headers, content=reponse.content)


def test_le_site_publie_et_le_flux_repond_304_tant_que_rien_ne_change(site):
    vide = site.get("/flux.json")
    assert vide.json()["documents"] == []
    assert (
        site.get("/flux.json", headers={"If-None-Match": vide.headers["etag"]}).status_code == 304
    )

    depot = site.put("/depot/mon texte.txt", content="AMENDEMENT N° 1".encode())
    assert depot.status_code == 201 and depot.json()["nom"] == "mon texte.txt"
    assert (
        site.get("/flux.json", headers={"If-None-Match": vide.headers["etag"]}).status_code == 200
    )
    assert site.get(depot.json()["url"]).content == "AMENDEMENT N° 1".encode()
    assert site.put("/depot/tableur.xlsx", content=b"x").status_code == 415
    assert site.get("/").status_code == 200


def test_la_surveillance_lit_chaque_depot_une_fois_et_lance_la_chaine(
    site, tmp_path, fabrique_sessions
):
    lancees = []
    surveillance = Surveillance(
        fabrique_sessions,
        connecteur(site, tmp_path),
        ensuite=[lambda fabrique: lancees.append("lots 2 à 4")],
    )

    assert surveillance() == 0  # site vide : connecté, rien à lire, rien à rattraper
    assert lancees == []
    for exemple in ("01_amendement_CII_depose.txt", "02_amendement_CII_adopte.txt"):
        site.put(f"/depot/{exemple}", content=(EXEMPLES / exemple).read_bytes())
        assert surveillance() == 1
        assert surveillance() == 0  # 304 : rien de nouveau, la chaîne ne repart pas
    assert lancees == ["lots 2 à 4", "lots 2 à 4"]

    with fabrique_sessions() as session:
        documents = session.query(Document).order_by(Document.id).all()
        assert [(d.identifiant, d.version, d.etape) for d in documents] == [
            ("DEMO-AMENDEMENT-I-2001", 1, None),
            ("DEMO-AMENDEMENT-I-2001", 2, "adoption"),
        ]
        statuts = [
            e.statut for e in session.query(ExecutionCollecte).order_by(ExecutionCollecte.id)
        ]
        assert statuts == ["ok", "ok", "ok"]  # connexion, puis un passage par dépôt
    assert (tmp_path / "bruts" / "source_demo" / "0001_01_amendement_CII_depose.txt").exists()


def test_une_coupure_du_site_est_inscrite_une_fois(tmp_path, fabrique_sessions):
    def panne(requete):
        raise httpx.ConnectError("refusé", request=requete)

    surveillance = Surveillance(
        fabrique_sessions,
        ConnecteurSourceDemo(
            "http://demo", tmp_path, httpx.Client(transport=httpx.MockTransport(panne))
        ),
    )
    assert surveillance() == 0 and surveillance() == 0
    with fabrique_sessions() as session:
        [execution] = session.query(ExecutionCollecte).all()
        assert execution.statut == "echec" and "injoignable" in (execution.message or "")


def test_au_redemarrage_la_chaine_rattrape_une_fois(site, tmp_path, fabrique_sessions):
    """Documents déjà en base (API arrêtée avant la fin de la chaîne) : au premier passage
    après le démarrage, rien n'est nouveau, mais les lots 2 à 4 tournent une fois."""
    exemple = "01_amendement_CII_depose.txt"
    site.put(f"/depot/{exemple}", content=(EXEMPLES / exemple).read_bytes())
    Surveillance(fabrique_sessions, connecteur(site, tmp_path))()  # avant l'arrêt

    lancees = []
    apres = Surveillance(
        fabrique_sessions, connecteur(site, tmp_path), ensuite=[lambda f: lancees.append(1)]
    )
    assert apres() == 0 and lancees == [1]
    assert apres() == 0 and lancees == [1]


def test_seul_le_dernier_depot_d_un_document_compte(site, tmp_path, fabrique_sessions):
    """Vu en vrai le 7 décembre : l'amendement déposé puis adopté sont tous deux dans le
    flux ; l'ancien état revenait à chaque passage et faisait échouer la collecte."""
    for exemple in ("01_amendement_CII_depose.txt", "02_amendement_CII_adopte.txt"):
        site.put(f"/depot/{exemple}", content=(EXEMPLES / exemple).read_bytes())
    lecteur = connecteur(site, tmp_path)
    [collecte] = list(lecteur.recuperer(datetime(2026, 12, 7).date()))
    assert [(d.identifiant, d.etape) for d in collecte.documents] == [
        ("DEMO-AMENDEMENT-I-2001", "adoption")
    ]

    surveillance = Surveillance(fabrique_sessions, connecteur(site, tmp_path))
    assert surveillance() == 1
    site.put(
        "/depot/03_texte_adopte_PLF.txt",
        content=(EXEMPLES / "03_texte_adopte_PLF.txt").read_bytes(),
    )
    assert surveillance() == 1  # l'amendement n'est pas réinséré
    with fabrique_sessions() as session:
        assert session.query(ExecutionCollecte).filter_by(statut="echec").count() == 0
