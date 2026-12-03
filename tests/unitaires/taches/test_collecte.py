from datetime import datetime
from typing import cast
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from leypilot.taches.collecte import (
    CibleSenat,
    SessionFactory,
    creer_planificateur_collecte,
    executer_collectes,
    lire_cibles_senat,
)

# Ces tests ne touchent pas la base : une fabrique factice suffit.
SANS_SESSION = cast(SessionFactory, lambda: None)


def test_planificateur_ajoute_19h_uniquement_pendant_examen_budget():
    planificateur = creer_planificateur_collecte(SANS_SESSION, [object()], budget_examen=True)

    travaux = {travail.id: travail for travail in planificateur.get_jobs()}

    assert set(travaux) == {"collecte-06h", "collecte-19h-budget"}
    for travail, heure in ((travaux["collecte-06h"], 6), (travaux["collecte-19h-budget"], 19)):
        prochain = travail.trigger.get_next_fire_time(
            None, datetime(2026, 1, 1, tzinfo=ZoneInfo("Europe/Paris"))
        )
        assert prochain.hour == heure
        assert prochain.minute == 0
        assert prochain.tzinfo == ZoneInfo("Europe/Paris")


def test_planificateur_ne_cree_pas_le_travail_de_19h_hors_budget():
    planificateur = creer_planificateur_collecte(SANS_SESSION, [object()])

    assert [travail.id for travail in planificateur.get_jobs()] == ["collecte-06h"]


def test_lire_cibles_senat_valide_et_interprete_le_mode_commission():
    assert lire_cibles_senat("2026-2027:138, 2026-2027:139:commission ") == (
        CibleSenat("2026-2027", "138"),
        CibleSenat("2026-2027", "139", True),
    )


def test_lire_cibles_senat_refuse_un_mode_inconnu():
    with pytest.raises(ValueError, match="commission"):
        lire_cibles_senat("2026-2027:138:pleniere")


def test_executer_collectes_commite_et_transmet_la_date_de_rattrapage(monkeypatch):
    class SessionTest:
        committed = False

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def commit(self):
            self.committed = True

    class Horloge(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 1, 2, 5, tzinfo=tz)

    session = SessionTest()
    appels = []
    monkeypatch.setattr("leypilot.taches.collecte.datetime", Horloge)

    executer_collectes(
        lambda: cast(Session, session),
        ["jorf", "senat"],
        "Europe/Paris",
        lambda session, connecteur, depuis: appels.append((connecteur, depuis)),
    )

    assert appels == [("jorf", datetime(2026, 1, 1).date()), ("senat", datetime(2026, 1, 1).date())]
    assert session.committed
