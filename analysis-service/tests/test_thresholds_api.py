"""Tests de l'API d'Analysis : seuils, /status, /health."""

import pytest
from sqlalchemy.exc import OperationalError

from app import analyzer, models
from app.database import get_db
from app.main import app

from .conftest import read_cursor

NEW_GLOBAL = {"sensor_type": "TEMPERATURE", "min_value": 0, "max_value": 45, "severity": "WARNING"}


# ----------------------------------- lecture -----------------------------------
def test_default_thresholds_are_listed(client):
    r = client.get("/thresholds")
    assert r.status_code == 200
    got = [(t["sensor_type"], t["min_value"], t["max_value"], t["severity"], t["plot_id"]) for t in r.json()]
    assert got == [
        ("TEMPERATURE", 5.0, 40.0, "CRITICAL", None),
        ("AIR_HUMIDITY", 30.0, 90.0, "WARNING", None),
        ("SOIL_MOISTURE", 20.0, 80.0, "WARNING", None),
    ]


# --------------------------------- creation ---------------------------------
def test_create_global_threshold(client):
    r = client.post("/thresholds", json=NEW_GLOBAL)
    assert r.status_code == 201
    body = r.json()
    assert body["id"] > 3
    assert body["plot_id"] is None
    assert len(client.get("/thresholds").json()) == 4


def test_create_threshold_for_one_plot(client):
    r = client.post("/thresholds", json={**NEW_GLOBAL, "plot_id": 2})
    assert r.status_code == 201
    assert r.json()["plot_id"] == 2


@pytest.mark.parametrize("lo, hi", [(40, 5), (10, 10)])
def test_min_must_be_lower_than_max(client, lo, hi):
    r = client.post("/thresholds", json={**NEW_GLOBAL, "min_value": lo, "max_value": hi})
    assert r.status_code == 422
    assert len(client.get("/thresholds").json()) == 3  # rien n'a ete cree


@pytest.mark.parametrize(
    "patch",
    [{"severity": "URGENT"}, {"sensor_type": "WIND"}, {"min_value": "froid"}],
)
def test_invalid_threshold_fields_are_rejected(client, patch):
    assert client.post("/thresholds", json={**NEW_GLOBAL, **patch}).status_code == 422


def test_missing_field_is_rejected(client):
    body = {k: v for k, v in NEW_GLOBAL.items() if k != "severity"}
    assert client.post("/thresholds", json=body).status_code == 422


@pytest.mark.parametrize("field", ["min_value", "max_value"])
@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-Infinity"])
def test_nan_and_infinity_thresholds_are_rejected(client, field, bad):
    """Un seuil NaN rendrait CHAQUE mesure anormale (comparaisons toujours fausses)."""
    values = {"min_value": "0", "max_value": "45", field: bad}
    raw = (
        '{"sensor_type": "TEMPERATURE", "min_value": %s, "max_value": %s, "severity": "WARNING"}'
        % (values["min_value"], values["max_value"])
    )
    r = client.post("/thresholds", content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert len(client.get("/thresholds").json()) == 3


# -------------------------------- modification --------------------------------
def test_update_only_max_value(client):
    r = client.put("/thresholds/1", json={"max_value": 45})
    assert r.status_code == 200
    body = r.json()
    assert body["max_value"] == 45
    assert body["min_value"] == 5.0          # inchange
    assert body["severity"] == "CRITICAL"    # inchange


def test_update_severity(client):
    r = client.put("/thresholds/2", json={"severity": "CRITICAL"})
    assert r.status_code == 200
    assert r.json()["severity"] == "CRITICAL"


def test_update_with_min_above_max_is_rejected_and_nothing_changes(client):
    r = client.put("/thresholds/1", json={"min_value": 50})  # max actuel = 40
    assert r.status_code == 422
    t = client.get("/thresholds").json()[0]
    assert (t["min_value"], t["max_value"]) == (5.0, 40.0)


def test_update_unknown_threshold_returns_404(client):
    assert client.put("/thresholds/999", json={"max_value": 45}).status_code == 404


@pytest.mark.parametrize("field", ["min_value", "max_value"])
def test_update_with_nan_is_rejected(client, field):
    raw = '{"%s": NaN}' % field
    r = client.put("/thresholds/1", content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    t = client.get("/thresholds").json()[0]
    assert (t["min_value"], t["max_value"]) == (5.0, 40.0)


# ----------------------------------- /status -----------------------------------
def test_status_exposes_cursor_and_counters(client, session_factory):
    with session_factory() as db:
        db.add(models.AnalysisState(id=1, last_measurement_id=5256))
        db.commit()
    analyzer.status["alert_up"] = False
    analyzer.status["last_error"] = "Alert Service indisponible (ConnectError)"
    body = client.get("/status").json()
    assert body["last_measurement_id"] == 5256
    assert body["alert_up"] is False
    assert body["last_error"] == "Alert Service indisponible (ConnectError)"
    assert set(body) >= {
        "last_measurement_id", "collection_up", "alert_up",
        "measurements_analyzed", "alerts_sent", "last_run_at", "last_error",
    }


def test_status_cursor_is_zero_before_first_run(client, session_factory):
    assert read_cursor(session_factory) is None
    assert client.get("/status").json()["last_measurement_id"] == 0


# ----------------------------------- /health -----------------------------------
def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "analysis", "database": "up"}


class BrokenSession:
    def execute(self, *a, **k):
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    def get(self, *a, **k):
        raise OperationalError("SELECT", {}, Exception("connection refused"))

    def scalars(self, *a, **k):
        raise OperationalError("SELECT", {}, Exception("connection refused"))

    def close(self):
        pass


def test_api_returns_503_when_database_is_down(client):
    app.dependency_overrides[get_db] = lambda: BrokenSession()
    for path in ("/health", "/thresholds", "/status"):
        r = client.get(path)
        assert r.status_code == 503, path
        assert r.json() == {"detail": "Base de donnees indisponible"}
