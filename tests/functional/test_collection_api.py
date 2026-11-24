"""Tests fonctionnels - Data Collection Service (boite noire, via HTTP)."""

import pytest


def test_health(collection):
    r = collection.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "data-collection", "database": "up"}


def test_post_valid_measurement(post_measurement):
    r = post_measurement(sensor_id=1, value=22.5, unit="C")
    assert r.status_code == 201
    body = r.json()
    assert isinstance(body["id"], int)
    assert body["sensor_id"] == 1
    assert body["plot_id"] == 1
    assert body["sensor_type"] == "TEMPERATURE"
    assert body["value"] == 22.5
    assert body["unit"] == "C"


@pytest.mark.parametrize(
    "sensor_id, value, unit, offset, expected",
    [
        (999999, 22.0, "C", 0, 404),    # capteur inconnu
        (2, 150.0, "%", 0, 422),        # humidite de l'air impossible
        (1, 95.0, "C", 0, 422),         # temperature impossible (> 80)
        (3, -5.0, "%", 0, 422),         # humidite du sol negative
        (1, 22.0, "F", 0, 422),         # mauvaise unite
        (1, 22.0, "C", 3600, 422),      # timestamp dans 1 heure
    ],
    ids=["capteur-inconnu", "humidite-150", "temperature-95",
         "sol-negatif", "mauvaise-unite", "timestamp-futur"],
)
def test_post_rejected(post_measurement, sensor_id, value, unit, offset, expected):
    r = post_measurement(sensor_id=sensor_id, value=value, unit=unit, offset_seconds=offset)
    assert r.status_code == expected


def test_post_nan_gives_422_not_500(collection):
    """Regression : NaN dans le JSON provoquait une erreur 500."""
    raw = b'{"sensor_id":1,"value":NaN,"unit":"C","timestamp":"2026-11-24T12:00:00Z"}'
    r = collection.post("/measurements", content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code == 422


def test_post_missing_field_gives_422(collection):
    r = collection.post("/measurements", json={"sensor_id": 1, "value": 22.0})
    assert r.status_code == 422


def test_latest_returns_one_measurement_per_sensor(collection, post_measurement, sensors):
    for sid, info in sensors.items():
        assert post_measurement(sid, info["normal"], info["unit"]).status_code == 201
    r = collection.get("/measurements/latest")
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 9
    assert {m["sensor_id"] for m in data} == set(sensors)
    for m in data:
        assert m["plot_id"] == sensors[m["sensor_id"]]["plot_id"]
        assert m["sensor_type"] == sensors[m["sensor_id"]]["type"]


def test_latest_filtered_by_plot(collection):
    r = collection.get("/measurements/latest", params={"plot_id": 1})
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 3
    assert all(m["plot_id"] == 1 for m in data)


def test_default_order_is_descending(collection):
    ids = [m["id"] for m in collection.get("/measurements", params={"limit": 5}).json()]
    assert ids == sorted(ids, reverse=True)


def test_since_id_returns_increasing_ids_after_cursor(collection, post_measurement):
    last = collection.get("/measurements", params={"limit": 1}).json()[0]["id"]
    for _ in range(3):
        assert post_measurement(1, 22.0, "C").status_code == 201
    r = collection.get("/measurements", params={"since_id": last, "limit": 1000})
    assert r.status_code == 200
    ids = [m["id"] for m in r.json()]
    assert len(ids) >= 3
    assert all(i > last for i in ids)
    assert ids == sorted(ids)


@pytest.mark.parametrize("limit", [0, 1001])
def test_limit_out_of_range_gives_422(collection, limit):
    assert collection.get("/measurements", params={"limit": limit}).status_code == 422


def test_stats_are_consistent(collection, post_measurement):
    assert post_measurement(1, 22.0, "C").status_code == 201
    r = collection.get("/stats", params={"plot_id": 1, "minutes": 60})
    assert r.status_code == 200
    stats = r.json()
    assert 1 in {s["sensor_id"] for s in stats}
    for s in stats:
        assert s["plot_id"] == 1
        assert s["count"] >= 1
        # tolerance 0.01 : la moyenne est arrondie a 2 decimales par l'API
        assert s["min"] - 0.01 <= s["avg"] <= s["max"] + 0.01


def test_stats_minutes_zero_gives_422(collection):
    assert collection.get("/stats", params={"minutes": 0}).status_code == 422