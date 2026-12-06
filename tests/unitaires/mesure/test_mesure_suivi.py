from datetime import UTC, date, datetime

import pytest

from leypilot.commun.llm import ClientFactice, ClientNonConfigure, ServiceLLM
from leypilot.commun.modeles.mesure import Mesure, ResumeMesure, VersionMesure
from leypilot.mesure.graduation import Niveau
from leypilot.mesure.requetes import (
    VueMesure,
    mesures_modifiees_depuis,
    mesures_publiees_depuis,
    vue_mesure,
)
from leypilot.mesure.resume import creer_resumeur
from leypilot.mesure.schemas import NatureDate, StatutMesure
from leypilot.mesure.suivi import RattachementIntrouvable, SuiviMesures

S = StatutMesure


def vue(session, mesure_id: int | None, aujourd_hui: date | None = None) -> VueMesure:
    """Vue d'une mesure qui doit exister (échoue clairement sinon)."""
    assert mesure_id is not None
    trouvee = vue_mesure(session, mesure_id, aujourd_hui)
    assert trouvee is not None
    return trouvee


def test_premier_changement_cree_la_mesure(session, fabrique):
    resultat = SuiviMesures(session).traiter(fabrique())

    mesure = session.get(Mesure, resultat.mesure_id)
    assert resultat.nouvelle_mesure
    assert mesure.statut == S.PROPOSEE
    assert mesure.date_entree_vigueur == date(2026, 1, 1)
    assert mesure.nature_date == NatureDate.CERTAINE
    assert [t.vers_statut for t in mesure.transitions] == [S.PROPOSEE]
    assert len(mesure.resumes) == 1


def test_parcours_complet_jusqu_a_l_application(session, fabrique):
    suivi = SuiviMesures(session)
    ids = {"dossier_legislatif": "PLF2026"}
    premier = suivi.traiter(fabrique(identifiant=1, identifiants=ids))
    suivi.traiter(
        fabrique(
            identifiant=2, evenement="adoption", date_document=date(2025, 12, 18), identifiants=ids
        )
    )
    suivi.traiter(
        fabrique(
            identifiant=3,
            evenement="publication",
            date_document=date(2025, 12, 31),
            identifiants=ids,
        )
    )

    assert suivi.appliquer_entrees_en_vigueur(date(2025, 12, 31)) == []
    assert suivi.appliquer_entrees_en_vigueur(date(2026, 1, 1)) == [premier.mesure_id]

    mesure = session.get(Mesure, premier.mesure_id)
    assert session.query(Mesure).count() == 1
    assert [t.vers_statut for t in mesure.transitions] == [
        S.PROPOSEE,
        S.VOTEE,
        S.PUBLIEE,
        S.APPLIQUEE,
    ]
    assert mesure.date_publication == date(2025, 12, 31)


def test_transition_interdite_marque_la_mesure_a_revoir(session, fabrique):
    suivi = SuiviMesures(session)
    premier = suivi.traiter(fabrique(identifiant=1))
    resultat = suivi.traiter(fabrique(identifiant=2, evenement="publication"))

    mesure = session.get(Mesure, premier.mesure_id)
    assert resultat.mesure_id == premier.mesure_id
    assert mesure.statut == S.PROPOSEE
    assert mesure.a_revoir
    assert resultat.erreurs


def test_rejet_d_une_mesure_inconnue_est_ignore(session, fabrique):
    """Vu le 6 décembre sur le PLF 2027 au Sénat : 29 amendements arrivés déjà rejetés
    comptaient comme 29 erreurs. Ce n'en est pas une : il n'y a rien à suivre."""
    resultat = SuiviMesures(session).traiter(fabrique(evenement="rejet"))
    assert resultat.mesure_id is None
    assert resultat.erreurs == []
    assert resultat.ignore is not None and "rejet" in resultat.ignore
    assert session.query(Mesure).count() == 0


def test_rattachement_ambigu_mis_en_attente_puis_confirme(session, fabrique):
    suivi = SuiviMesures(session, seuil_auto=99, seuil_humain=50)
    premier = suivi.traiter(fabrique(identifiant=1, parametre="taux du crédit d'impôt innovation"))
    ambigu = suivi.traiter(
        fabrique(identifiant=2, evenement="adoption", parametre="taux majoré outre-mer")
    )

    assert ambigu.en_attente_id is not None
    assert ambigu.mesure_id is None
    assert session.get(Mesure, premier.mesure_id).statut == S.PROPOSEE  # rien n'a bougé

    [attente] = suivi.rattachements_en_attente()
    confirme = suivi.confirmer_rattachement(attente.id)
    assert confirme.mesure_id == premier.mesure_id
    assert session.get(Mesure, premier.mesure_id).statut == S.VOTEE
    assert suivi.rattachements_en_attente() == []
    with pytest.raises(RattachementIntrouvable):
        suivi.confirmer_rattachement(attente.id)


def test_rattachement_refuse_cree_une_nouvelle_mesure(session, fabrique):
    suivi = SuiviMesures(session, seuil_auto=99, seuil_humain=50)
    suivi.traiter(fabrique(identifiant=1, parametre="taux du crédit d'impôt innovation"))
    ambigu = suivi.traiter(fabrique(identifiant=2, parametre="taux majoré outre-mer"))

    assert ambigu.en_attente_id is not None
    refuse = suivi.refuser_rattachement(ambigu.en_attente_id)
    assert refuse.nouvelle_mesure
    assert session.query(Mesure).count() == 2


def test_resume_jamais_refait_pour_le_meme_changement(session, fabrique):
    suivi = SuiviMesures(session)
    premier = suivi.traiter(fabrique(identifiant=1))
    second = suivi.traiter(fabrique(identifiant=1))
    assert premier.resume_id == second.resume_id
    assert session.query(ResumeMesure).count() == 1


def test_date_certaine_pas_ecrasee_par_une_estimation(session, fabrique):
    suivi = SuiviMesures(session)
    ids = {"dossier_legislatif": "PLF2026"}
    premier = suivi.traiter(fabrique(identifiant=1, identifiants=ids))
    suivi.traiter(fabrique(identifiant=2, evenement="adoption", identifiants=ids))
    sans_clause = "le taux : « 30 % » est remplacé par le taux : « 20 % » au k du II."
    suivi.traiter(
        fabrique(
            identifiant=3,
            evenement="publication",
            date_document=date(2025, 12, 31),
            identifiants=ids,
            texte_source=sans_clause,
        )
    )
    mesure = session.get(Mesure, premier.mesure_id)
    assert (mesure.date_entree_vigueur, mesure.nature_date) == (
        date(2026, 1, 1),
        NatureDate.CERTAINE,
    )


def test_vues_pour_les_lots_3_et_4(session, fabrique):
    debut = datetime(2000, 1, 1, tzinfo=UTC)
    suivi = SuiviMesures(session)
    premier = suivi.traiter(fabrique(identifiant=1))
    assert mesures_publiees_depuis(session, debut) == []

    etat = vue(session, premier.mesure_id, date(2025, 11, 20))
    assert etat.niveau == "information"
    assert etat.jours_restants == 42
    assert (etat.resume or "").startswith("CII :")
    assert vue_mesure(session, 999) is None

    suivi.traiter(fabrique(identifiant=2, evenement="adoption"))
    suivi.traiter(
        fabrique(identifiant=3, evenement="publication", date_document=date(2025, 12, 31))
    )
    assert [m.id for m in mesures_publiees_depuis(session, debut)] == [premier.mesure_id]
    assert vue(session, premier.mesure_id).niveau == "action"


# --- Contrat de sortie vers la personne 3 ------------------------------------------


def test_la_mesure_porte_les_valeurs_et_les_conditions(session, fabrique):
    suivi = SuiviMesures(session)
    ids = {"dossier_legislatif": "PLF2026"}
    premier = suivi.traiter(fabrique(identifiant=1, identifiants=ids, conditions=("PME",)))
    # Le texte voté retient 25 % au lieu des 20 % de l'amendement, avec une condition de plus.
    suivi.traiter(
        fabrique(
            identifiant=2,
            evenement="adoption",
            nouvelle_valeur="25 %",
            identifiants=ids,
            conditions=("PME", "dépenses exposées en France"),
        )
    )
    etat = vue(session, premier.mesure_id)
    assert (etat.ancienne_valeur, etat.nouvelle_valeur) == ("30 %", "25 %")
    assert etat.conditions == ("PME", "dépenses exposées en France")


def test_chaque_changement_laisse_une_version_reliee_a_son_document(session, fabrique):
    suivi = SuiviMesures(session)
    ids = {"dossier_legislatif": "PLF2026"}
    premier = suivi.traiter(fabrique(identifiant=1, document_id=10, identifiants=ids))
    suivi.traiter(fabrique(identifiant=2, document_id=20, evenement="adoption", identifiants=ids))
    suivi.traiter(fabrique(identifiant=2, document_id=20, evenement="adoption", identifiants=ids))

    versions = session.query(VersionMesure).order_by(VersionMesure.id).all()
    assert [(v.changement_id, v.document_id, v.methode) for v in versions] == [
        (1, 10, "creation"),
        (2, 20, "similarite"),
    ]
    assert vue(session, premier.mesure_id).documents == (10, 20)


def test_rattachement_confirme_par_un_humain_est_trace(session, fabrique):
    suivi = SuiviMesures(session, seuil_auto=99, seuil_humain=50)
    suivi.traiter(fabrique(identifiant=1, parametre="taux du crédit d'impôt innovation"))
    ambigu = suivi.traiter(
        fabrique(identifiant=2, evenement="adoption", parametre="taux majoré outre-mer")
    )
    assert ambigu.en_attente_id is not None
    suivi.confirmer_rattachement(ambigu.en_attente_id)
    version = session.query(VersionMesure).filter_by(changement_id=2).one()
    assert version.methode == "humain"


def test_mesures_modifiees_depuis_le_dernier_passage(session, fabrique):
    suivi = SuiviMesures(session)
    debut = datetime(2000, 1, 1, tzinfo=UTC)
    premier = suivi.traiter(fabrique(identifiant=1))
    session.flush()
    assert [m.id for m in mesures_modifiees_depuis(session, debut)] == [premier.mesure_id]
    futur = datetime(2999, 1, 1, tzinfo=UTC)
    assert mesures_modifiees_depuis(session, futur) == []


# --- Résumé en attente, relancé plus tard ------------------------------------------


def test_resume_en_attente_puis_relance(session, fabrique):
    en_panne = SuiviMesures(session, resumeur=creer_resumeur(ServiceLLM(ClientNonConfigure())))
    resultat = en_panne.traiter(fabrique(identifiant=1))
    etat = vue(session, resultat.mesure_id)
    assert etat.resume_en_attente
    assert (etat.resume or "").startswith("CII :")  # texte provisoire du gabarit

    # Toujours en panne : rien ne change.
    assert en_panne.relancer_resumes_en_attente() == []

    # Le LLM répond de nouveau.
    client = ClientFactice(
        {
            "s3_citation": [
                '{"citation": "le taux : « 30 % » est remplacé par le taux : « 20 % »"}'
            ],
            "s3_resume": [
                '{"resume": "Le taux du CII baisse de 30 % à 20 % au 1er janvier 2026."}'
            ],
        }
    )
    retabli = SuiviMesures(session, resumeur=creer_resumeur(ServiceLLM(client)))
    assert retabli.relancer_resumes_en_attente() == [resultat.mesure_id]

    etat = vue(session, resultat.mesure_id)
    assert not etat.resume_en_attente
    assert etat.resume == "Le taux du CII baisse de 30 % à 20 % au 1er janvier 2026."
    assert session.query(ResumeMesure).filter_by(en_attente=True).count() == 0
    assert retabli.relancer_resumes_en_attente() == []


def test_amendement_adopte_laisse_la_mesure_proposee(session, fabrique):
    suivi = SuiviMesures(session)
    ids = {"dossier_legislatif": "PLF2026", "numero_amendement": "I-1234"}
    premier = suivi.traiter(fabrique(identifiant=1, identifiants=ids))
    adopte = suivi.traiter(
        fabrique(
            identifiant=2,
            evenement="adoption_amendement",
            date_document=date(2025, 11, 5),
            identifiants=ids,
        )
    )

    assert premier.mesure_id is not None
    assert adopte.mesure_id == premier.mesure_id
    assert adopte.transition is None
    vue = vue_mesure(session, premier.mesure_id)
    assert vue is not None
    assert (vue.statut, vue.niveau, vue.amendement_adopte) == (
        S.PROPOSEE,
        Niveau.INFORMATION,
        True,
    )

    # Seul le texte définitivement adopté fait passer la mesure « votée ».
    vote = suivi.traiter(
        fabrique(
            identifiant=3,
            evenement="adoption",
            date_document=date(2025, 12, 18),
            identifiants={"dossier_legislatif": "PLF2026"},
        )
    )
    assert vote.transition == S.VOTEE


# --- Amendements concurrents (revue du 2026-12-03) ------------------------------------


def _amendement(fabrique, identifiant: int, numero: str, nouvelle: str, evenement="depot"):
    return fabrique(
        identifiant=identifiant,
        document_id=100 + identifiant,
        evenement=evenement,
        nouvelle_valeur=nouvelle,
        passage_cite=f"le taux : « 30 % » est remplacé par le taux : « {nouvelle} »",
        texte_source=(
            "I. – Au premier alinéa du k du II de l'article 244 quater B du code général des "
            f"impôts, le taux : « 30 % » est remplacé par le taux : « {nouvelle} »."
        ),
        identifiants={"numero_amendement": numero},
    )


def test_un_amendement_concurrent_rejete_n_abandonne_pas_la_reforme(session, fabrique):
    suivi = SuiviMesures(session)
    reforme = suivi.traiter(_amendement(fabrique, 1, "I-2211", "20 %"))
    concurrent = suivi.traiter(_amendement(fabrique, 2, "I-3000", "25 %"))
    suivi.traiter(_amendement(fabrique, 3, "I-3000", "25 %", evenement="rejet"))

    # Deux propositions de valeurs différentes : deux mesures distinctes.
    assert concurrent.nouvelle_mesure and concurrent.mesure_id != reforme.mesure_id
    vivante = session.get(Mesure, reforme.mesure_id)
    assert vivante.numeros_amendement == ["I-2211"]
    assert (vivante.nouvelle_valeur, vivante.statut) == ("20 %", S.PROPOSEE)
    assert session.get(Mesure, concurrent.mesure_id).statut == S.ABANDONNEE


def test_amendements_identiques_la_mesure_vit_tant_qu_un_seul_reste(session, fabrique):
    suivi = SuiviMesures(session)
    premier = suivi.traiter(_amendement(fabrique, 1, "I-2211", "20 %"))
    identique = suivi.traiter(_amendement(fabrique, 2, "I-2300", "20 %"))
    assert identique.mesure_id == premier.mesure_id
    mesure = session.get(Mesure, premier.mesure_id)
    assert mesure.numeros_amendement == ["I-2211", "I-2300"]

    suivi.traiter(_amendement(fabrique, 3, "I-2211", "20 %", evenement="rejet"))
    assert mesure.statut == S.PROPOSEE  # I-2300 porte encore la mesure

    suivi.traiter(_amendement(fabrique, 4, "I-2300", "20 %", evenement="rejet"))
    assert mesure.statut == S.ABANDONNEE


def test_le_rejet_d_un_amendement_n_abandonne_pas_l_article_du_projet(session, fabrique):
    suivi = SuiviMesures(session)
    projet = suivi.traiter(fabrique(identifiant=1, identifiants={"dossier_legislatif": "PLF"}))
    soutien = suivi.traiter(_amendement(fabrique, 2, "I-2211", "20 %"))
    assert soutien.mesure_id == projet.mesure_id

    suivi.traiter(_amendement(fabrique, 3, "I-2211", "20 %", evenement="rejet"))
    assert session.get(Mesure, projet.mesure_id).statut == S.PROPOSEE


def test_un_rejet_ne_reprend_pas_les_valeurs_de_l_amendement_rejete(session, fabrique):
    suivi = SuiviMesures(session)
    projet = suivi.traiter(fabrique(identifiant=1))
    suivi.traiter(_amendement(fabrique, 2, "I-2211", "20 %"))
    rejet = _amendement(fabrique, 3, "I-2211", "20 %", evenement="rejet")
    rejet = rejet.model_copy(update={"nouvelle_valeur": "22 %"})
    suivi.traiter(rejet)
    assert session.get(Mesure, projet.mesure_id).nouvelle_valeur == "20 %"


def test_amendements_identiques_meme_resume_sans_erreur(session, fabrique):
    """Vu le 6 décembre sur les amendements réels de l'AN : plusieurs groupes déposent
    le même amendement. Quand le LLM échoue, le résumé provisoire (gabarit) n'a pas la
    version du résumeur LLM : le second était inséré en double (contrainte uq_resume),
    et l'erreur, à la relance, annulait toute la nuit du lot 2."""
    en_panne = SuiviMesures(session, resumeur=creer_resumeur(ServiceLLM(ClientNonConfigure())))
    premier = en_panne.traiter(fabrique(identifiant=1))
    second = en_panne.traiter(fabrique(identifiant=2), forcer_nouvelle=True)

    assert premier.erreurs == second.erreurs == []
    assert second.mesure_id != premier.mesure_id
    assert second.resume_id == premier.resume_id

    client = ClientFactice(
        {
            "s3_citation": [
                '{"citation": "le taux : « 30 % » est remplacé par le taux : « 20 % »"}'
            ]
            * 2,
            "s3_resume": ['{"resume": "Le taux du CII baisse de 30 % à 20 %."}'] * 2,
        }
    )
    retabli = SuiviMesures(session, resumeur=creer_resumeur(ServiceLLM(client)))
    assert retabli.relancer_resumes_en_attente() == [premier.mesure_id]
    # Ici le LLM oublie la date : son résumé est refusé, on retombe sur le même gabarit,
    # déjà en base. Il est réutilisé au lieu d'être inséré une seconde fois.
    assert session.query(ResumeMesure).filter_by(en_attente=True).count() == 0
