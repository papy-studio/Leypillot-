from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest

from leypilot.alertes.generateur import EtatAlerteExistante, empreinte_etape, generer_alertes
from leypilot.alertes.modeles import (
    AvisAlerte,
    ExpositionClient,
    MesureEntrante,
    ParametresConsultant,
)

AUJ = date(2026, 11, 28)


def mesure(id=1, dispositif: Any = "CII", statut="votee", jours: int | None = 42, **kw):
    return MesureEntrante(
        id=id,
        dispositif=dispositif,
        parametre="taux",
        ancienne_valeur="30 %",
        nouvelle_valeur="20 %",
        statut=statut,
        date_entree_vigueur=AUJ + timedelta(days=jours) if jours is not None else None,
        **kw,
    )


def expo(cid, client_id, aide, mesure_id=1, ecart=None):
    return ExpositionClient(
        consultant_id=cid,
        mesure_id=mesure_id,
        client_id=client_id,
        raison_sociale=f"Client {client_id}",
        aide_exposee_eur=Decimal(aide),
        ecart_eur=None if ecart is None else Decimal(ecart),
    )


def params(cid=1, **kw):
    return {cid: ParametresConsultant(consultant_id=cid, **kw)}


def existante(m, expos):
    return {(1, m.id): EtatAlerteExistante(m.statut, empreinte_etape(m, expos))}


def test_une_alerte_par_consultant_concerne_seulement():
    expos = [expo(1, 1, 120000), expo(2, 2, 90000)]
    res = generer_alertes([mesure()], expos, {**params(1), **params(2), **params(3)}, AUJ)
    assert sorted(a.consultant_id for a in res.alertes) == [1, 2]
    assert any(e["consultant_id"] == 3 and "aucun client" in e["raison"] for e in res.ecartees)


def test_isolement_les_clients_d_un_autre_consultant_n_apparaissent_pas():
    expos = [expo(1, 1, 120000), expo(2, 2, 90000)]
    res = generer_alertes([mesure()], expos, {**params(1), **params(2)}, AUJ)
    a1 = next(a for a in res.alertes if a.consultant_id == 1)
    assert [c.client_id for c in a1.clients_concernes] == [1]


def test_impacts_d_une_autre_mesure_ne_comptent_pas():
    expos = [expo(1, 1, 120000, mesure_id=1), expo(1, 2, 999999, mesure_id=2)]
    res = generer_alertes([mesure(id=1)], expos, params(), AUJ)
    assert res.alertes[0].aide_exposee_eur == Decimal("120000")


def test_ecart_de_p3_somme_dans_l_alerte():
    expos = [expo(1, 1, 120000, ecart=40000), expo(1, 2, 60000, ecart=10000)]
    a = generer_alertes([mesure()], expos, params(), AUJ).alertes[0]
    assert a.ecart_eur == Decimal("50000") and a.aide_exposee_eur == Decimal("180000")


def test_ecart_absent_tant_que_p3_n_a_pas_chiffre():
    a = generer_alertes([mesure()], [expo(1, 1, 120000)], params(), AUJ).alertes[0]
    assert a.ecart_eur is None


def test_seuil_score_du_consultant_filtre():
    expos = [expo(1, 1, 5000)]
    m = mesure(statut="proposee", jours=None)
    assert generer_alertes([m], expos, params(seuil_score=10), AUJ).alertes
    res = generer_alertes([m], expos, params(seuil_score=90), AUJ)
    assert not res.alertes
    assert "seuil" in res.ecartees[0]["raison"]


def test_dispositif_non_suivi():
    res = generer_alertes([mesure()], [expo(1, 1, 120000)], params(dispositifs_suivis=["CIR"]), AUJ)
    assert not res.alertes


def test_inclure_sans_client():
    res = generer_alertes([mesure()], [], params(inclure_sans_client=True, seuil_score=0), AUJ)
    assert len(res.alertes) == 1 and res.alertes[0].nb_clients == 0
    assert res.alertes[0].niveau == "information"


def test_plafond_journalier_garde_les_meilleures_et_jamais_les_urgentes():
    expos = [
        expo(1, 1, 120000, mesure_id=1),
        expo(1, 2, 30000, mesure_id=2),
        expo(1, 3, 30000, mesure_id=3),
    ]
    mesures = [
        mesure(1),  # urgente
        mesure(2, "CIR", statut="proposee"),
        mesure(3, "JEI", statut="proposee", jours=None),
    ]
    res = generer_alertes(mesures, expos, params(max_alertes_par_jour=1, seuil_score=0), AUJ)
    assert {a.mesure_id for a in res.alertes} == {1}  # l'urgente passe, la seule place est prise
    res = generer_alertes(mesures, expos, params(max_alertes_par_jour=2, seuil_score=0), AUJ)
    assert {a.mesure_id for a in res.alertes} == {1, 2}


def test_plafond_tient_compte_des_alertes_deja_creees():
    m = mesure(2, "CIR", statut="proposee")
    res = generer_alertes(
        [m],
        [expo(1, 2, 30000, mesure_id=2)],
        params(max_alertes_par_jour=2, seuil_score=0),
        AUJ,
        nouvelles_deja_creees_aujourdhui={1: 2},
    )
    assert not res.alertes


def test_regroupement_pas_de_doublon_sans_nouvelle_etape():
    m, expos = mesure(), [expo(1, 1, 120000)]
    res = generer_alertes([m], expos, params(), AUJ, alertes_existantes=existante(m, expos))
    assert not res.alertes


def test_regroupement_mise_a_jour_a_la_nouvelle_etape():
    avant, expos = mesure(statut="proposee"), [expo(1, 1, 120000)]
    res = generer_alertes(
        [mesure(statut="publiee")],
        expos,
        params(seuil_score=100),
        AUJ,
        alertes_existantes=existante(avant, expos),
    )
    assert len(res.alertes) == 1
    assert res.alertes[0].est_mise_a_jour  # mise à jour même sous le seuil
    assert res.alertes[0].statut_mesure == "publiee"


def test_mise_a_jour_quand_p3_rechiffre_sans_que_la_mesure_change():
    m = mesure()
    avant = [expo(1, 1, 120000)]
    apres = [expo(1, 1, 120000, ecart=40000)]  # P3 vient de chiffrer l'écart
    res = generer_alertes([m], apres, params(), AUJ, alertes_existantes=existante(m, avant))
    assert len(res.alertes) == 1 and res.alertes[0].est_mise_a_jour
    assert res.alertes[0].ecart_eur == Decimal("40000")


def test_empreinte_stable_quel_que_soit_le_format_du_montant():
    m = mesure()
    assert empreinte_etape(m, [expo(1, 1, "120000.00")]) == empreinte_etape(m, [expo(1, 1, 120000)])


def test_mesure_abandonnee_clot_l_alerte_existante_sans_en_creer():
    m, expos = mesure(statut="abandonnee", jours=None), [expo(1, 1, 120000)]
    assert not generer_alertes([m], expos, params(), AUJ).alertes
    res = generer_alertes([m], expos, params(), AUJ, alertes_existantes=existante(mesure(), expos))
    assert res.alertes[0].niveau == "information" and res.alertes[0].est_mise_a_jour


def test_mesure_a_verifier_signalee_dans_le_titre():
    res = generer_alertes([mesure(a_verifier=True)], [expo(1, 1, 120000)], params(), AUJ)
    assert "à vérifier" in res.alertes[0].titre


def test_avis_pas_utile_exige_un_motif():
    with pytest.raises(ValueError):
        AvisAlerte(utile=False, commentaire=None)
    assert AvisAlerte(utile=False, motif="deja_connu", commentaire=None).motif == "deja_connu"
