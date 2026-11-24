"""Tests de lecture et de resolution : GET /alerts, /alerts/{id}, /alerts/summary, PATCH resolve, /health."""

import pytest
from sqlalchemy.exc import OperationalError

from app.database import get_db
from app.main import app

from .conftest import alert_payload, create


# ----------------------------------- liste -----------------------------------
def test_empty_list(client):
    r = client.get("/alerts")
    assert r.status_code == 200
    assert r.json() == []


def test_most_recent_alert_comes_first(client):
    ids = [create(client, m)["id"] for m in (1, 2, 3)]
    assert [a["id"] for a in client.get("/alerts").json()] == sorted(ids, reverse=True)


def test_filter_by_status(client):
    a = create(client, 1)
    create(client, 2)
    client.patch(f"/alerts/{a['id']}/resolve")
    assert [x["measurement_id"] for x in client.get("/alerts?status=OPEN").json()] == [2]
    assert [x["measurement_id"] for x in client.get("/alerts?status=RESOLVED").json()] == [1]


def test_filter_by_severity(client):
    create(client, 1, severity="CRITICAL")
    create(client, 2, severity="WARNING")
    assert [x["measurement_id"] for x in client.get("/alerts?severity=WARNING").json()] == [2]


def test_filter_by_plot(client):
    create(client, 1, plot_id=1)
    create(client, 2, plot_id=2)
    assert [x["measurement_id"] for x in client.get("/alerts?plot_id=2").json()] == [2]
    assert client.get("/alerts?plot_id=99").json() == []


def test_filters_can_be_combined(client):
    create(client, 1, plot_id=1, severity="CRITICAL")
    create(client, 2, plot_id=1, severity="WARNING")
    create(client, 3, plot_id=2, severity="WARNING")
    got = client.get("/alerts?plot_id=1&severity=WARNING&status=OPEN").json()
    assert [x["measurement_id"] for x in got] == [2]


def test_pagination(client):
    for m in range(1, 6):
        create(client, m)
    page1 = client.get("/alerts?limit=2&offset=0").json()
    page2 = client.get("/alerts?limit=2&offset=2").json()
    page3 = client.get("/alerts?limit=2&offset=4").json()
    assert [len(page1), len(page2), len(page3)] == [2, 2, 1]
    all_ids = [a["id"] for a in page1 + page2 + page3]
    assert len(set(all_ids)) == 5  # pas de doublon entre les pages


@pytest.mark.parametrize("query", ["limit=0", "limit=501", "offset=-1", "status=DONE", "severity=URGENT"])
def test_invalid_query_parameters_are_rejected(client, query):
    assert client.get(f"/alerts?{query}").status_code == 422


# --------------------------------- detail ---------------------------------
def test_get_one_alert(client):
    a = create(client, 1)
    r = client.get(f"/alerts/{a['id']}")
    assert r.status_code == 200
    assert r.json()["measurement_id"] == 1


def test_get_unknown_alert_returns_404(client):
    r = client.get("/alerts/999")
    assert r.status_code == 404
    assert "introuvable" in r.json()["detail"]


# --------------------------------- resolve ---------------------------------
def test_resolve_alert(client):
    a = create(client, 1)
    r = client.patch(f"/alerts/{a['id']}/resolve")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "RESOLVED"
    assert body["resolved_at"] is not None
    assert client.get(f"/alerts/{a['id']}").json()["status"] == "RESOLVED"


def test_resolve_is_idempotent_and_keeps_first_resolution_date(client):
    a = create(client, 1)
    first = client.patch(f"/alerts/{a['id']}/resolve").json()
    second = client.patch(f"/alerts/{a['id']}/resolve")
    assert second.status_code == 200
    assert second.json()["resolved_at"] == first["resolved_at"]


def test_resolve_unknown_alert_returns_404(client):
    assert client.patch("/alerts/999/resolve").status_code == 404


# --------------------------------- summary ---------------------------------
def test_summary_on_empty_database(client):
    assert client.get("/alerts/summary").json() == {
        "total": 0, "open": 0, "resolved": 0, "critical_open": 0, "warning_open": 0,
    }


def test_summary_counts(client):
    create(client, 1, severity="CRITICAL")
    create(client, 2, severity="CRITICAL")
    create(client, 3, severity="WARNING")
    resolved = create(client, 4, severity="CRITICAL")
    client.patch(f"/alerts/{resolved['id']}/resolve")
    assert client.get("/alerts/summary").json() == {
        "total": 4,
        "open": 3,
        "resolved": 1,
        "critical_open": 2,   # l'alerte resolue n'est plus comptee comme ouverte
        "warning_open": 1,
    }


def test_summary_route_is_not_mistaken_for_an_alert_id(client):
    """/alerts/summary ne doit pas etre lu comme /alerts/{alert_id}."""
    assert client.get("/alerts/summary").status_code == 200


# ----------------------------------- health -----------------------------------
def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "alert", "database": "up"}


class BrokenSession:
    """Fausse session : PostgreSQL est 'arrete'."""

    def execute(self, *a, **k):
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    def scalar(self, *a, **k):
        raise OperationalError("SELECT", {}, Exception("connection refused"))

    def scalars(self, *a, **k):
        raise OperationalError("SELECT", {}, Exception("connection refused"))

    def get(self, *a, **k):
        raise OperationalError("SELECT", {}, Exception("connection refused"))

    def close(self):
        pass


def test_api_returns_503_when_database_is_down(client):
    app.dependency_overrides[get_db] = lambda: BrokenSession()
    for method, path in [("get", "/health"), ("get", "/alerts"), ("get", "/alerts/summary"),
                         ("get", "/alerts/1"), ("patch", "/alerts/1/resolve")]:
        r = getattr(client, method)(path)
        assert r.status_code == 503, path
        assert r.json() == {"detail": "Base de donnees indisponible"}
    r = client.post("/alerts", json=alert_payload(1))
    assert r.status_code == 503
