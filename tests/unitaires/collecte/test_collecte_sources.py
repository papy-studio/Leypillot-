"""S1 et A1 : connecteurs (sur des fichiers reconstitués) et contrôle de complétude."""

import io
import tarfile
from datetime import date

import httpx
import pytest
from aide_collecte import DECRET, LOI, amendement_an, fabriquer_archive_an, fabriquer_archive_jorf

from leypilot.collecte.completude import controler_numeros, controler_sommaire, trous
from leypilot.collecte.sources import assemblee, bofip, jorf, senat
from leypilot.collecte.sources.base import Source, TypeTexte, etape_depuis_sort, telecharger
from leypilot.collecte.sources.dila import archives_publiees

# ------------------------------------------------------------------ complétude


def test_trous():
    assert trous([44, 45, 47, 48]) == [46]
    assert trous([]) == []


def test_controle_du_sommaire():
    rapport = controler_sommaire(["A", "B", "C"], ["A", "C", "Z"], [1, 3])
    assert not rapport.complet
    assert rapport.ecarts == [
        "absent de l'archive : B",
        "hors sommaire : Z",
        "séquence manquante : 2",
    ]
    assert controler_sommaire(["A"], ["A"], [1]).complet


def test_controle_des_numeros():
    assert controler_numeros([1, 2, 4], "amendement").ecarts == ["amendement manquant : 3"]


# ------------------------------------------------------------------ JO (DILA)


def test_jorf_lit_l_archive_et_controle_le_sommaire(archive_jorf):
    collecte = jorf.lire_fichier(archive_jorf)
    assert collecte.controle.complet
    assert (collecte.controle.attendus, collecte.controle.recus, collecte.nb_lus) == (2, 2, 2)
    (loi,) = collecte.documents  # le décret est hors périmètre
    assert (loi.source, loi.identifiant, loi.type_texte) == (Source.JORF, LOI, TypeTexte.LOI)
    assert loi.nor == "ECOX0000000L" and loi.date_document == date(2025, 2, 15)
    # Les articles suivent l'ordre de la structure, pas celui de l'archive.
    assert loi.texte.index("Article 55") < loi.texte.index("Article 56")
    assert "le taux : « 30 % » est remplacé par le taux : « 20 % »" in loi.texte


def test_jorf_signale_un_texte_absent(tmp_path):
    collecte = jorf.lire_fichier(fabriquer_archive_jorf(tmp_path, oublier_decret=True))
    assert collecte.controle.ecarts == [f"JO n° 40 : absent de l'archive : {DECRET}"]


def test_jorf_liste_des_archives():
    page = '<a href="JORF_20261121-003012.tar.gz">x</a> <a href="JORF_20261122-003015.tar.gz">'
    assert archives_publiees(page, date(2026, 11, 22)) == ["JORF_20261122-003015.tar.gz"]


# ------------------------------------------------------------------ Assemblée nationale


def test_assemblee(archive_an):
    collecte = assemblee.lire_archive(archive_an)
    (i_2211,) = collecte.documents
    assert i_2211.numero_amendement == "I-2211"
    assert i_2211.etape == "adoption"
    # Daté du vote, pas du dépôt : la transition « votée » du lot 2 porte la bonne date.
    assert i_2211.date_document == date(2024, 10, 25)
    assert i_2211.meta["date_depot"] == date(2024, 10, 17)
    assert i_2211.texte.startswith("APRÈS L'ARTICLE 13")
    assert collecte.controle.ecarts == ["PRJLANR5L17B0324 [AN] : amendement manquant : 2210"]


def test_le_connecteur_an_ne_filtre_pas_par_date(tmp_path, monkeypatch):
    """Revue de Papy : un amendement déposé en octobre et adopté la veille de la tâche de
    nuit doit être revu, sinon le lot 2 n'apprend jamais l'adoption."""
    archive = fabriquer_archive_an(tmp_path)
    monkeypatch.setattr(assemblee, "telecharger", lambda *_: archive)
    (collecte,) = assemblee.ConnecteurAN(tmp_path).recuperer(date(2026, 11, 26))
    assert [d.etape for d in collecte.documents] == ["adoption"]


def test_an_valeur_absente_au_format_xsi_nil():
    """Vu le 6 décembre sur le vrai fichier de l'AN : une date sans valeur s'écrit
    {"@xsi:nil": "true"}. Le connecteur s'arrêtait net sur le premier amendement concerné."""
    nul = {"@xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance", "@xsi:nil": "true"}
    donnees = amendement_an(2211, "<p>Le taux est porté à 20 %.</p>")
    donnees["amendement"]["cycleDeVie"].update(dateSort=nul, sort=nul)

    document = assemblee.document_amendement(donnees)

    assert document.date_document == date(2024, 10, 17)  # date du dépôt
    assert document.etape is None and document.etat["date_sort"] is None


def test_sort_vers_etape():
    assert etape_depuis_sort("Adopté") == "adoption"
    for sort in ("Rejeté", "Tombé", "Retiré avant séance", "Non soutenu", "Irrecevable LOLF"):
        assert etape_depuis_sort(sort) == "rejet"
    assert etape_depuis_sort(None) is None


# ------------------------------------------------------------------ Sénat


def test_senat_fichier_cp1252(tmp_path):
    entete = (
        "Numéro \tSubdivision \tDate de dépôt \tSort \tDate de saisie du sort \tDispositif "
        "\tObjet \tUrl amendement "
    )
    lignes = [
        "sep=\t",
        entete,
        "I-1179\tArticle 13\t2024-11-20\tRejeté\t2024-11-23\tLe crédit d'impôt recherche "
        "est modifié.\tx\t",
        "I-1180\tArticle 14\t2024-11-20\tAdopté\t2024-11-23\tSans rapport.\ty\t",
        "I-1182\tArticle 15\t2024-11-21\t\t\tSans rapport.\tz\t",
    ]
    chemin = tmp_path / "jeu_complet_2024-2025_143.csv"
    chemin.write_bytes("\r\n".join(lignes).encode("cp1252"))
    collecte = senat.lire_fichier(chemin, "2024-2025", 143)
    (doc,) = collecte.documents
    assert (doc.identifiant, doc.etape, doc.date_document) == (
        "2024-2025/143/I-1179",
        "rejet",
        date(2024, 11, 23),  # date du sort, pas du dépôt
    )
    assert collecte.controle.ecarts == ["partie I : amendement manquant : 1181"]


# ------------------------------------------------------------------ BOFiP


def test_bofip_controle_par_numero_de_flux():
    lien = "https://bofip.impots.gouv.fr/opendata/flux/{}"
    flux = [
        {"telechargement": lien.format(45), "date_de_fin": "2026-11-04"},
        {"telechargement": lien.format(47), "date_de_fin": "2026-11-18"},
    ]
    rapport = bofip.controler_liste(flux, date(2026, 11, 20))
    assert rapport.ecarts == ["flux BOFiP manquant : 46"]
    rapport = bofip.controler_liste(flux, date(2026, 12, 10))
    assert "dernier flux terminé le 2026-11-18, il y a 22 jours" in rapport.ecarts


def _document_bofip(interne: str, boi: str, titre: str) -> str:
    """Au format des vraies archives : le premier identifiant est interne, le second
    porte l'identifiant juridique au bout de l'adresse."""
    return (
        '<document type="Contenu"><dc:dublincore xmlns:dc="http://purl.org/dc/elements/1.1">'
        f"<dc:title>{titre}</dc:title><dc:date>2026-11-18</dc:date>"
        f"<dc:identifier>{interne}</dc:identifier>"
        f"<dc:identifier>https://bofip.impots.gouv.fr/bofip/{interne}.html/identifiant={boi}"
        "-20261118</dc:identifier></dc:dublincore></document>"
    )


def test_bofip_lit_les_series_suivies_et_les_rescrits(tmp_path):
    chemin = tmp_path / "flux.tgz"
    documents = (
        (
            "a",
            "6498-PGP",
            "BOI-BIC-RICI-10-10-20-20",
            "BIC - Crédit d’impôt recherche",
            "<p>Le b du II de l’article 244 quater B du CGI dispose que…</p>",
        ),
        (
            "b",
            "14813-PGP",
            "BOI-RES-BIC-000228",
            "RES - Crédit d’impôt recherche - Rescrit",
            "<p>Frais de trajet des personnels de recherche.</p>",
        ),
        ("c", "14935-PGP", "BOI-RES-TVA-000249", "RES - TVA", "<p>Taux de TVA.</p>"),
    )
    with tarfile.open(chemin, "w:gz") as archive:
        for dossier, interne, boi, titre, html in documents:
            for nom, contenu in (
                (f"{dossier}/document.xml", _document_bofip(interne, boi, titre)),
                (f"{dossier}/data.html", html),
            ):
                donnees = contenu.encode()
                info = tarfile.TarInfo(nom)
                info.size = len(donnees)
                archive.addfile(info, io.BytesIO(donnees))
    collecte = bofip.lire_archive(chemin)
    assert collecte.nb_lus == 3
    serie, rescrit = sorted(collecte.documents, key=lambda d: d.identifiant)
    assert serie.identifiant == "BOI-BIC-RICI-10-10-20-20"  # pas « 6498-PGP »
    assert serie.meta["identifiant_interne"] == "6498-PGP"
    assert serie.url_officielle.endswith("identifiant=BOI-BIC-RICI-10-10-20-20-20261118")
    assert serie.type_texte == TypeTexte.DOCTRINE
    # Le rescrit n'est pas dans la série RICI, mais il parle du CIR : filtre large.
    assert rescrit.identifiant == "BOI-RES-BIC-000228"
    assert rescrit.meta["serie_suivie"] is False


def test_un_amendement_rectifie_garde_son_identite():
    """Vu dans le vrai fichier du Sénat : « I-74 rect. sexies » est le même amendement que
    « I-74 », dans une nouvelle version."""
    from leypilot.collecte.sources.base import numero_de_base

    assert numero_de_base("I-74 rect. sexies") == "I-74"
    assert numero_de_base("I-11 rect.") == "I-11"
    assert numero_de_base("I-2211 (Rect)") == "I-2211"
    assert numero_de_base("CF1411") == "CF1411"


def test_jorf_ne_controle_que_l_archive_de_la_nuit(tmp_path):
    """Vu dans les vraies archives : le soir, la DILA republie une partie du JO du jour et
    d'anciens JO. Seule l'archive de la nuit (avant 6 h) porte le JO complet."""
    archive = fabriquer_archive_jorf(tmp_path, oublier_decret=True)
    soir = archive.with_name("JORF_20250215-213442.tar.gz")
    archive.rename(soir)
    collecte = jorf.lire_fichier(soir)
    assert collecte.controle.complet and collecte.controle.attendus == 0
    assert [d.identifiant for d in collecte.documents] == [LOI]


def test_jorf_ignore_un_ancien_texte_republie(tmp_path):
    archive = fabriquer_archive_jorf(tmp_path)
    plus_tard = archive.with_name("JORF_20260601-003012.tar.gz")  # loi du 15/02/2025
    archive.rename(plus_tard)
    assert jorf.lire_fichier(plus_tard).documents == []


def _faux_bofip(monkeypatch, tmp_path, fin: str):
    import hashlib

    contenu = io.BytesIO()
    with tarfile.open(fileobj=contenu, mode="w:gz"):
        pass
    archive = contenu.getvalue()
    flux = [
        {
            "telechargement": "https://bofip.impots.gouv.fr/opendata/flux/47",
            "date_de_fin": fin,
            "nom_du_fichier": "flux_47.tgz",
            "empreinte": "https://exemple/md5",
        }
    ]

    def telecharger(_client, _url, chemin):
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(archive)
        return chemin

    monkeypatch.setattr(bofip, "lister_flux", lambda _client: flux)
    monkeypatch.setattr(bofip, "telecharger", telecharger)
    monkeypatch.setattr(bofip, "md5_attendu", lambda *_: hashlib.md5(archive).hexdigest())
    return bofip.ConnecteurBOFiP(tmp_path)


def test_bofip_prend_une_archive_parue_apres_sa_date_de_fin(monkeypatch, tmp_path):
    """Vu lors du test du 1er décembre : une archive hebdomadaire paraît plusieurs jours
    après sa date de fin. Un filtre sur cette date la faisait manquer pour toujours."""
    from datetime import timedelta

    fin = (date.today() - timedelta(days=5)).isoformat()
    connecteur = _faux_bofip(monkeypatch, tmp_path, fin)
    (collecte,) = connecteur.recuperer(date.today() - timedelta(days=1))
    assert collecte.fichier == "flux_47.tgz"

    # Deuxième passage : rien de nouveau, mais la source a répondu et le contrôle reste.
    (vide,) = connecteur.recuperer(date.today())
    assert (vide.fichier, vide.documents) == (None, [])
    assert vide.controle.complet


# ------------------------------------------------------------------ téléchargement


class _CoupeAuMilieu(httpx.ByteStream):
    """Corps qui envoie la moitié puis coupe, comme le serveur de la DILA le 6 décembre."""

    def __iter__(self):
        yield self._stream[: len(self._stream) // 2]
        raise httpx.RemoteProtocolError("Server disconnected without sending a response.")


def _serveur_qui_coupe(contenu: bytes, plages: list, etag: str = '"v1"', change: bytes = b""):
    """Coupe la première réponse au milieu. Si ``change`` est donné, le fichier a été
    republié entre-temps : le serveur ignore alors la reprise (If-Range) et renvoie tout."""

    def serveur(requete: httpx.Request) -> httpx.Response:
        plage, si = requete.headers.get("Range"), requete.headers.get("If-Range")
        plages.append((plage, si))
        if plage is None:
            entetes = {"ETag": etag, "Content-Length": str(len(contenu))}
            return httpx.Response(200, headers=entetes, stream=_CoupeAuMilieu(contenu))
        if change:
            return httpx.Response(200, headers={"ETag": '"v2"'}, content=change)
        debut = int(plage.removeprefix("bytes=").rstrip("-"))
        entetes = {"Content-Range": f"bytes {debut}-{len(contenu) - 1}/{len(contenu)}"}
        return httpx.Response(206, headers=entetes, content=contenu[debut:])

    return httpx.MockTransport(serveur)


def test_telecharger_reprend_apres_une_coupure(tmp_path):
    contenu, plages = bytes(range(256)) * 100, []
    with httpx.Client(transport=_serveur_qui_coupe(contenu, plages)) as client:
        chemin = telecharger(client, "https://exemple/LEGI.tar.gz", tmp_path / "L.tar.gz", pause=0)

    assert chemin.read_bytes() == contenu
    assert plages == [(None, None), (f"bytes={len(contenu) // 2}-", '"v1"')]
    assert not (tmp_path / "L.tar.gz.partiel").exists()


def test_telecharger_repart_de_zero_si_le_fichier_a_change(tmp_path):
    """Vu le 6 décembre : l'AN a republié son archive pendant le téléchargement."""
    ancien, nouveau, plages = b"A" * 1000, b"B" * 1200, []
    with httpx.Client(transport=_serveur_qui_coupe(ancien, plages, change=nouveau)) as client:
        chemin = telecharger(client, "https://exemple/AN.zip", tmp_path / "AN.zip", pause=0)

    assert chemin.read_bytes() == nouveau  # jamais un mélange des deux


def test_telecharger_abandonne_apres_le_dernier_essai(tmp_path):
    def serveur(_requete: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("injoignable")

    with httpx.Client(transport=httpx.MockTransport(serveur)) as client:
        with pytest.raises(httpx.ConnectError):
            telecharger(client, "https://exemple/x", tmp_path / "x", essais=2, pause=0)
    assert not (tmp_path / "x").exists()
