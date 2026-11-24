"""Tests de POST /alerts : creation et IDEMPOTENCE (une seule alerte par mesure)."""

import pytest

from app import main as alert_main

from .conftest import alert_payload, create


def test_create_alert(client):
    r = client.post("/alerts", json=alert_payload(5257))
    assert r.status_code == 201
    body = r.json()
    assert body["id"] >= 1
    assert body["measurement_id"] == 5257
    assert body["measurement_value"] == 55.0
    assert body["severity"] == "CRITICAL"
    assert body["status"] == "OPEN"
    assert body["resolved_at"] is None
    assert body["created_at"]


# ------------------------------- idempotence -------------------------------
def test_same_measurement_twice_returns_200_and_same_alert(client):
    first = client.post("/alerts", json=alert_payload(5257))
    second = client.post("/alerts", json=alert_payload(5257))
    assert first.status_code == 201
    assert second.status_code == 200          # deja connue : pas une erreur
    assert second.json()["id"] == first.json()["id"]


def test_replay_creates_no_duplicate(client):
    """Cas du rattrapage apres panne : Analysis renvoie la meme mesure plusieurs fois."""
    for _ in range(5):
        client.post("/alerts", json=alert_payload(5257))
    alerts = client.get("/alerts").json()
    assert len(alerts) == 1
    assert client.get("/alerts/summary").json()["total"] == 1


def test_resend_does_not_overwrite_the_existing_alert(client):
    original = create(client, 7, measurement_value=55.0, message="premiere")
    again = client.post("/alerts", json=alert_payload(7, measurement_value=99.0, message="deuxieme"))
    assert again.status_code == 200
    assert again.json()["measurement_value"] == 55.0
    assert again.json()["message"] == "premiere"
    assert again.json()["id"] == original["id"]


def test_resend_of_a_resolved_alert_does_not_reopen_it(client):
    created = create(client, 7)
    client.patch(f"/alerts/{created['id']}/resolve")
    again = client.post("/alerts", json=alert_payload(7))
    assert again.status_code == 200
    assert again.json()["status"] == "RESOLVED"


def test_different_measurements_create_different_alerts(client):
    a = create(client, 1)
    b = create(client, 2)
    assert a["id"] != b["id"]
    assert len(client.get("/alerts").json()) == 2


def test_concurrent_duplicate_is_handled_by_the_unique_constraint(client, monkeypatch):
    """Deux envois SIMULTANES de la meme mesure : le 2e passe la verification 'existe deja ?'
    avant que le 1er ait enregistre, puis la contrainte UNIQUE le refuse. Le service doit
    alors renvoyer l'alerte existante (200) et non planter (500)."""
    first = create(client, 42)
    real_find = alert_main._find_by_measurement
    calls = {"n": 0}

    def find_with_race(db, measurement_id):
        calls["n"] += 1
        if calls["n"] == 1:
            return None  # "l'autre n'a pas encore enregistre"
        return real_find(db, measurement_id)

    monkeypatch.setattr(alert_main, "_find_by_measurement", find_with_race)
    r = client.post("/alerts", json=alert_payload(42))
    assert r.status_code == 200
    assert r.json()["id"] == first["id"]
    monkeypatch.undo()
    assert len(client.get("/alerts").json()) == 1


# ------------------------------- validation -------------------------------
@pytest.mark.parametrize("missing", ["plot_id", "sensor_id", "threshold_id", "measurement_id",
                                     "measurement_value", "severity", "message"])
def test_missing_field_is_rejected(client, missing):
    body = alert_payload(1)
    del body[missing]
    assert client.post("/alerts", json=body).status_code == 422


@pytest.mark.parametrize("patch", [{"severity": "URGENT"}, {"severity": "critical"},
                                   {"measurement_value": "chaud"}, {"plot_id": "un"}])
def test_invalid_field_is_rejected(client, patch):
    assert client.post("/alerts", json=alert_payload(1, **patch)).status_code == 422
    assert client.get("/alerts").json() == []


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-Infinity"])
def test_nan_and_infinity_values_are_rejected(client, bad):
    """Une alerte NaN ferait echouer (500) TOUTES les lectures de la liste d'alertes."""
    raw = (
        '{"plot_id": 1, "sensor_id": 1, "threshold_id": 1, "measurement_id": 1, '
        '"measurement_value": %s, "severity": "CRITICAL", "message": "x"}' % bad
    )
    r = client.post("/alerts", content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert client.get("/alerts").status_code == 200
    assert client.get("/alerts").json() == []
