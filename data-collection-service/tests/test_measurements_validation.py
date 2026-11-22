"""Tests de validation de POST /measurements.

Regle de conception testee : Data Collection rejette seulement l'IMPOSSIBLE
(humidite 150 %), et accepte le possible-mais-anormal (48 C) que le service
Analysis signalera ensuite.

Capteurs de test : 1 = TEMPERATURE (C), 2 = AIR_HUMIDITY (%), 3 = SOIL_MOISTURE (%).
"""

from datetime import datetime, timedelta, timezone

import pytest


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def post(client, sensor_id=1, value=23.4, unit="C", timestamp=None):
    return client.post(
        "/measurements",
        json={
            "sensor_id": sensor_id,
            "value": value,
            "unit": unit,
            "timestamp": timestamp or iso(now_utc()),
        },
    )


def stored_count(client) -> int:
    return len(client.get("/measurements?limit=1000").json())


# ------------------------------ cas valides ------------------------------
def test_valid_measurement_is_created(client):
    r = post(client, sensor_id=1, value=23.4, unit="C")
    assert r.status_code == 201
    body = r.json()
    assert body["id"] >= 1
    assert body["sensor_id"] == 1
    assert body["plot_id"] == 1
    assert body["sensor_type"] == "TEMPERATURE"
    assert body["value"] == 23.4
    assert body["unit"] == "C"


@pytest.mark.parametrize(
    "sensor_id, value, unit",
    [
        (1, -50.0, "C"),   # limites basses et hautes ACCEPTEES (bornes incluses)
        (1, 80.0, "C"),
        (2, 0.0, "%"),
        (2, 100.0, "%"),
        (3, 0.0, "%"),
        (3, 100.0, "%"),
    ],
)
def test_boundary_values_are_accepted(client, sensor_id, value, unit):
    assert post(client, sensor_id, value, unit).status_code == 201


@pytest.mark.parametrize("value", [48.0, 55.0, -20.0])
def test_abnormal_but_possible_temperature_is_accepted(client, value):
    """48 C est anormal (seuil Analysis : 5-40) mais possible : Collection l'accepte."""
    assert post(client, sensor_id=1, value=value, unit="C").status_code == 201


# ----------------------------- valeurs impossibles -----------------------------
@pytest.mark.parametrize(
    "sensor_id, value, unit",
    [
        (1, 80.1, "C"),
        (1, -50.1, "C"),
        (1, 1000.0, "C"),
        (2, 150.0, "%"),   # l'exemple du cahier : humidite 150 %
        (2, -0.1, "%"),
        (3, 100.1, "%"),
        (3, -5.0, "%"),
    ],
)
def test_impossible_values_are_rejected(client, sensor_id, value, unit):
    r = post(client, sensor_id, value, unit)
    assert r.status_code == 422
    assert "impossible" in r.json()["detail"]


def test_rejected_measurement_is_not_stored(client):
    assert post(client, sensor_id=2, value=150.0, unit="%").status_code == 422
    assert stored_count(client) == 0


# --------------------------------- unite ---------------------------------
@pytest.mark.parametrize(
    "sensor_id, unit",
    [(1, "%"), (1, "F"), (2, "C"), (3, "C"), (3, "mm")],
)
def test_wrong_unit_is_rejected(client, sensor_id, unit):
    r = post(client, sensor_id, 20.0, unit)
    assert r.status_code == 422
    assert "Unite invalide" in r.json()["detail"]


def test_empty_unit_is_rejected(client):
    assert post(client, 1, 20.0, "").status_code == 422


# ---------------------------------- capteur ----------------------------------
def test_unknown_sensor_returns_404(client):
    r = post(client, sensor_id=999)
    assert r.status_code == 404
    assert "introuvable" in r.json()["detail"]


# --------------------------------- horodatage ---------------------------------
def test_timestamp_far_in_the_future_is_rejected(client):
    r = post(client, timestamp=iso(now_utc() + timedelta(minutes=10)))
    assert r.status_code == 422
    assert "futur" in r.json()["detail"]


def test_timestamp_slightly_in_the_future_is_accepted(client):
    """Tolerance de 5 minutes (horloges legerement desynchronisees)."""
    assert post(client, timestamp=iso(now_utc() + timedelta(minutes=3))).status_code == 201


def test_old_timestamp_is_accepted(client):
    """Indispensable pour le rattrapage : le simulateur renvoie ses mesures gardees en tampon."""
    assert post(client, timestamp=iso(now_utc() - timedelta(hours=2))).status_code == 201


def test_timestamp_without_timezone_is_treated_as_utc(client):
    naive = now_utc().strftime("%Y-%m-%dT%H:%M:%S")
    assert post(client, timestamp=naive).status_code == 201


def test_invalid_timestamp_is_rejected(client):
    assert post(client, timestamp="pas-une-date").status_code == 422


# ------------------------------ format du JSON ------------------------------
def test_missing_field_is_rejected(client):
    r = client.post("/measurements", json={"sensor_id": 1, "value": 20.0, "unit": "C"})
    assert r.status_code == 422


def test_value_must_be_a_number(client):
    r = client.post(
        "/measurements",
        json={"sensor_id": 1, "value": "chaud", "unit": "C", "timestamp": iso(now_utc())},
    )
    assert r.status_code == 422


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-Infinity"])
def test_nan_and_infinity_are_rejected(client, bad):
    raw = '{"sensor_id": 1, "value": %s, "unit": "C", "timestamp": "%s"}' % (bad, iso(now_utc()))
    r = client.post("/measurements", content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
