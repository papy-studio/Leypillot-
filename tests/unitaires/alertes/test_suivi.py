from datetime import UTC, datetime, timedelta

from leypilot.alertes.modeles import ParametresConsultant
from leypilot.alertes.suivi import AlerteSuivie, alertes_a_relancer, part_alertes_utiles

T0 = datetime(2026, 11, 28, 8, tzinfo=UTC)


def alerte(id=1, niveau="urgent", version=1, nb_relances=0, derniere=None):
    return AlerteSuivie(
        id=id,
        consultant_id=1,
        niveau=niveau,
        version=version,
        mis_a_jour_le=T0,
        nb_relances=nb_relances,
        derniere_relance_le=derniere,
    )


P = {1: ParametresConsultant(consultant_id=1, relance_heures=24, nb_relances_max=2)}


def test_relance_urgente_non_lue_apres_delai():
    assert alertes_a_relancer([alerte()], {}, P, T0 + timedelta(hours=25)) == [1]
    assert alertes_a_relancer([alerte()], {}, P, T0 + timedelta(hours=2)) == []


def test_pas_de_relance_si_lue_ou_information_ou_max_atteint():
    plus_tard = T0 + timedelta(days=3)
    assert alertes_a_relancer([alerte()], {1: 1}, P, plus_tard) == []
    assert alertes_a_relancer([alerte(niveau="information")], {}, P, plus_tard) == []
    assert alertes_a_relancer([alerte(nb_relances=2)], {}, P, plus_tard) == []


def test_relance_si_nouvelle_version_non_lue():
    assert alertes_a_relancer([alerte(version=2)], {1: 1}, P, T0 + timedelta(hours=25)) == [1]


def test_part_utiles():
    assert part_alertes_utiles([]) is None
    assert part_alertes_utiles([True, True, False, True]) == 0.75
