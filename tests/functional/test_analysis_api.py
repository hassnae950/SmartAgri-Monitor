"""Tests fonctionnels - Analysis Service (boite noire, via HTTP).

Les seuils n'ont pas de DELETE dans l'API : les creations de test visent une
parcelle INEXISTANTE (999999), donc un seuil cree par erreur ne toucherait
aucune vraie mesure.
"""

import pytest

JSON = {"Content-Type": "application/json"}
UNKNOWN_PLOT = 999999


def _global_thresholds(analysis):
    return [t for t in analysis.get("/thresholds").json() if t["plot_id"] is None]


def test_health(analysis):
    r = analysis.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "analysis", "database": "up"}


def test_status_contains_expected_keys(analysis):
    r = analysis.get("/status")
    assert r.status_code == 200
    expected = {
        "last_measurement_id", "collection_up", "alert_up",
        "measurements_analyzed", "alerts_sent", "last_run_at", "last_error",
    }
    body = r.json()
    assert expected <= set(body)
    assert isinstance(body["last_measurement_id"], int)


def test_default_global_thresholds_exist(analysis):
    types = {t["sensor_type"] for t in _global_thresholds(analysis)}
    assert {"TEMPERATURE", "AIR_HUMIDITY", "SOIL_MOISTURE"} <= types


def test_thresholds_are_well_formed(analysis):
    data = analysis.get("/thresholds").json()
    assert data
    for t in data:
        assert t["min_value"] < t["max_value"]
        assert t["severity"] in ("WARNING", "CRITICAL")


@pytest.mark.parametrize(
    "min_value, max_value",
    [(50, 10), (20, 20)],
    ids=["min-superieur-a-max", "min-egal-max"],
)
def test_create_threshold_min_not_below_max_gives_422(analysis, min_value, max_value):
    body = {
        "sensor_type": "TEMPERATURE", "min_value": min_value, "max_value": max_value,
        "severity": "WARNING", "plot_id": UNKNOWN_PLOT,
    }
    assert analysis.post("/thresholds", json=body).status_code == 422


def test_create_threshold_invalid_sensor_type_gives_422(analysis):
    body = {
        "sensor_type": "PRESSION", "min_value": 1, "max_value": 2,
        "severity": "WARNING", "plot_id": UNKNOWN_PLOT,
    }
    assert analysis.post("/thresholds", json=body).status_code == 422


def test_create_threshold_nan_gives_422_not_500(analysis):
    raw = (
        b'{"sensor_type":"TEMPERATURE","min_value":NaN,"max_value":40,'
        b'"severity":"WARNING","plot_id":999999}'
    )
    assert analysis.post("/thresholds", content=raw, headers=JSON).status_code == 422


def test_update_unknown_threshold_gives_404(analysis):
    assert analysis.put("/thresholds/999999", json={"min_value": 1.0}).status_code == 404


def test_update_with_min_above_max_gives_422_and_changes_nothing(analysis):
    t = _global_thresholds(analysis)[0]
    r = analysis.put(f"/thresholds/{t['id']}", json={"min_value": t["max_value"] + 1})
    assert r.status_code == 422
    after = next(x for x in analysis.get("/thresholds").json() if x["id"] == t["id"])
    assert after == t  # le rollback a bien annule la modification


def test_update_with_same_value_is_accepted_and_unchanged(analysis):
    t = _global_thresholds(analysis)[0]
    r = analysis.put(f"/thresholds/{t['id']}", json={"min_value": t["min_value"]})
    assert r.status_code == 200
    assert r.json() == t


def test_update_nan_gives_422_not_500(analysis):
    t = _global_thresholds(analysis)[0]
    r = analysis.put(
        f"/thresholds/{t['id']}", content=b'{"min_value": NaN}', headers=JSON
    )
    assert r.status_code == 422