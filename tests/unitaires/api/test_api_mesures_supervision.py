from datetime import UTC, date, datetime, timedelta

from leypilot.api.routes_supervision import etats_sources
from leypilot.commun.modeles.collecte import ExecutionCollecte
from leypilot.commun.modeles.mesure import Mesure, ResumeMesure, TransitionMesure


def ajouter_mesure_client_b(base) -> Mesure:
    mesure = Mesure(
        dispositif="CII",
        article_vise="244 quater B",
        parametre="taux",
        statut="votee",
        date_entree_vigueur=date(2027, 1, 1),
        nature_date="certaine",
    )
    base.add(mesure)
    base.flush()
    base.add_all(
        [
            TransitionMesure(
                mesure_id=mesure.id,
                de_statut=None,
                vers_statut="proposee",
                evenement="depot",
                date_evenement=date(2026, 10, 10),
            ),
            TransitionMesure(
                mesure_id=mesure.id,
                de_statut="proposee",
                vers_statut="votee",
                evenement="adoption",
                date_evenement=date(2026, 11, 27),
            ),
            ResumeMesure(
                mesure_id=mesure.id,
                changement_id=1,
                empreinte_texte="a" * 64,
                empreinte_changement="b" * 64,
                version="s3_resume.v2",
                methode="llm",
                texte="Le taux du CII passe de 30 % à 20 % à compter du 1er janvier 2027.",
                citation="« 30 % » est remplacé par « 20 % »",
            ),
        ]
    )
    base.commit()
    return mesure


def test_liste_et_detail_des_mesures(client, base, entetes):
    mesure = ajouter_mesure_client_b(base)
    [resumee] = client.get("/api/mesures", headers=entetes).json()
    assert resumee["statut"] == "votee"
    assert resumee["resume"]["texte"].startswith("Le taux du CII passe")
    assert client.get("/api/mesures?statut=publiee", headers=entetes).json() == []

    detail = client.get(f"/api/mesures/{mesure.id}", headers=entetes).json()
    assert [e["vers_statut"] for e in detail["etapes"]] == ["proposee", "votee"]
    assert client.get("/api/mesures/999", headers=entetes).status_code == 404


def test_supervision_signale_echec_ecart_et_silence(base):
    maintenant = datetime(2026, 12, 2, 8, tzinfo=UTC)
    base.add_all(
        [
            ExecutionCollecte(source="JORF", statut="ok", fin=maintenant - timedelta(hours=2)),
            ExecutionCollecte(source="SENAT", statut="echec", message="site indisponible"),
            ExecutionCollecte(source="AN", statut="ecart", nb_manquants=2, fin=maintenant),
            ExecutionCollecte(source="BOFIP", statut="ok", fin=maintenant - timedelta(days=3)),
        ]
    )
    base.commit()
    etats = {e.source: e for e in etats_sources(base, maintenant)}
    assert etats["JORF"].alerte is None
    assert etats["SENAT"].alerte == "Dernière collecte en échec : site indisponible."
    assert etats["AN"].alerte == "Écart de complétude : 2 texte(s) manquant(s)."
    assert etats["BOFIP"].alerte == "Pas de collecte depuis plus de 36 heures."
    assert etats["LEGI"].alerte == "Aucune collecte enregistrée pour cette source."


def test_route_supervision(client, entetes):
    assert len(client.get("/api/supervision/collecte", headers=entetes).json()) == 5
