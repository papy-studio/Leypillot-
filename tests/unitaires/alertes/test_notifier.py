import sys
import types
from typing import Any

import pytest

from leypilot.alertes import notifier


def test_client_principal_prefere_l_ecart_puis_l_aide():
    clients = [
        {"raison_sociale": "A", "aide_exposee_eur": "50000", "ecart_eur": None},
        {"raison_sociale": "B", "aide_exposee_eur": "120000", "ecart_eur": "40000"},
    ]
    assert notifier.client_principal(clients) == ("B", 40000.0)  # montants reçus en chaînes (JSONB)
    assert notifier.client_principal([clients[0]]) == ("A", 50000.0)
    assert notifier.client_principal([]) == (None, None)


def test_semaines():
    assert notifier.semaines_restantes(42) == 6
    assert notifier.semaines_restantes(-3) == 0
    assert notifier.semaines_restantes(None) is None


@pytest.fixture
def faux_push(monkeypatch):
    envois = []
    mod: Any = types.ModuleType("leypilot.api.push")
    mod.notification_urgente = lambda client, montant, semaines, alerte_id: (
        "N",
        client,
        montant,
        semaines,
        alerte_id,
    )

    def envoyer(session, consultant_id, notif):
        if consultant_id == 99:
            raise RuntimeError("abonnement expiré")
        envois.append((consultant_id, notif))

    mod.envoyer_notification = envoyer
    monkeypatch.setitem(sys.modules, "leypilot.api.push", mod)
    return envois


def _el(id, niveau="urgent", cid=1):
    return {
        "id": id,
        "consultant_id": cid,
        "niveau": niveau,
        "jours_restants": 42,
        "clients_concernes": [
            {"raison_sociale": "B", "aide_exposee_eur": 120000, "ecart_eur": 40000}
        ],
    }


def test_seules_les_urgentes_sont_poussees(faux_push):
    ok, ko = notifier.envoyer_alertes_urgentes(None, [_el(1), _el(2, "information")])
    assert (ok, ko) == (1, 0)
    assert faux_push == [(1, ("N", "B", 40000.0, 6, 1))]


def test_un_echec_n_empeche_pas_les_autres(faux_push):
    ok, ko = notifier.envoyer_alertes_urgentes(None, [_el(1, cid=99), _el(2)])
    assert (ok, ko) == (1, 1)


def test_module_push_absent_leve_une_erreur_au_lieu_d_etre_ignore(monkeypatch):
    monkeypatch.setitem(sys.modules, "leypilot.api.push", None)  # provoque ImportError
    with pytest.raises(ImportError):
        notifier.envoyer_alertes_urgentes(None, [_el(1)])
