"""Tests de lecture : GET /measurements (contrat utilise par Analysis), /stats et /health."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import OperationalError

from app.database import get_db
from app.main import app


def post_value(client, value, sensor_id=1, unit="C"):
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = client.post(
        "/measurements",
        json={"sensor_id": sensor_id, "value": value, "unit": unit, "timestamp": ts},
    )
    assert r.status_code == 201
    return r.json()["id"]


# ------------------------ since_id : lecture "au fil de l'eau" ------------------------
def test_since_id_returns_only_newer_measurements_in_ascending_order(client):
    ids = [post_value(client, v) for v in (20.0, 21.0, 22.0, 23.0)]

    r = client.get(f"/measurements?since_id={ids[1]}")
    assert r.status_code == 200
    got = [m["id"] for m in r.json()]
    assert got == [ids[2], ids[3]]  # seulement id > since_id, du plus ancien au plus recent


def test_since_id_beyond_last_id_returns_empty_list(client):
    last = post_value(client, 20.0)
    assert client.get(f"/measurements?since_id={last}").json() == []


def test_since_id_respects_limit(client):
    for v in (20.0, 21.0, 22.0, 23.0):
        post_value(client, v)
    r = client.get("/measurements?since_id=0&limit=2")
    assert len(r.json()) == 2


def test_default_order_without_since_id_is_newest_first(client):
    ids = [post_value(client, v) for v in (20.0, 21.0, 22.0)]
    got = [m["id"] for m in client.get("/measurements").json()]
    assert got == sorted(ids, reverse=True)


def test_explicit_order_asc(client):
    ids = [post_value(client, v) for v in (20.0, 21.0, 22.0)]
    got = [m["id"] for m in client.get("/measurements?order=asc").json()]
    assert got == sorted(ids)


# ------------------------------------- filtres -------------------------------------
def test_filter_by_sensor_id(client):
    post_value(client, 20.0, sensor_id=1, unit="C")
    post_value(client, 55.0, sensor_id=2, unit="%")
    r = client.get("/measurements?sensor_id=2")
    assert [m["sensor_id"] for m in r.json()] == [2]


def test_filter_by_plot_id(client):
    post_value(client, 20.0)
    assert len(client.get("/measurements?plot_id=1").json()) == 1
    assert client.get("/measurements?plot_id=99").json() == []


@pytest.mark.parametrize("query", ["limit=0", "limit=1001", "since_id=-1", "order=sideways"])
def test_invalid_query_parameters_are_rejected(client, query):
    assert client.get(f"/measurements?{query}").status_code == 422


# ------------------------------------- stats -------------------------------------
def test_stats_min_max_avg_count(client):
    post_value(client, 20.0)
    post_value(client, 30.0)
    r = client.get("/stats?minutes=60")
    assert r.status_code == 200
    stat = r.json()[0]
    assert stat["sensor_id"] == 1
    assert stat["count"] == 2
    assert stat["min"] == 20.0
    assert stat["max"] == 30.0
    assert stat["avg"] == 25.0


def test_stats_window_must_be_positive(client):
    assert client.get("/stats?minutes=0").status_code == 422


# ------------------------------------ health ------------------------------------
def test_health_is_ok_when_database_is_up(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "data-collection", "database": "up"}


class BrokenSession:
    """Fausse session dont la base est 'injoignable' (simule PostgreSQL arrete)."""

    def execute(self, *args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    def get(self, *args, **kwargs):
        raise OperationalError("SELECT", {}, Exception("connection refused"))

    def close(self):
        pass


@pytest.fixture()
def broken_database(client):
    app.dependency_overrides[get_db] = lambda: BrokenSession()
    yield
    # la fixture "client" nettoie dependency_overrides a la fin du test


def test_health_returns_503_when_database_is_down(client, broken_database):
    r = client.get("/health")
    assert r.status_code == 503
    assert r.json() == {"detail": "Base de donnees indisponible"}


def test_post_measurement_returns_503_when_database_is_down(client, broken_database):
    """Panne de la base : reponse propre 503 (pas de plantage) ; le simulateur reessaiera."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = client.post(
        "/measurements", json={"sensor_id": 1, "value": 20.0, "unit": "C", "timestamp": ts}
    )
    assert r.status_code == 503
