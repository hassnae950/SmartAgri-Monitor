"""Tests fonctionnels - Alert Service (boite noire, via HTTP)."""

import pytest

JSON = {"Content-Type": "application/json"}


def test_health(alert):
    r = alert.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "alert", "database": "up"}


def test_create_then_resend_is_idempotent(make_alert, alert):
    r1, body = make_alert()
    assert r1.status_code == 201
    first = r1.json()
    assert first["status"] == "OPEN"
    assert first["severity"] == "WARNING"
    assert first["measurement_id"] == body["measurement_id"]

    # meme mesure renvoyee : 200 et MEME alerte (pas de doublon)
    r2, _ = make_alert(measurement_id=body["measurement_id"])
    assert r2.status_code == 200
    assert r2.json()["id"] == first["id"]

    listed = alert.get("/alerts", params={"plot_id": 1, "limit": 500}).json()
    same = [a for a in listed if a["measurement_id"] == body["measurement_id"]]
    assert len(same) == 1


def test_invalid_severity_gives_422(make_alert):
    r, _ = make_alert(severity="URGENT")
    assert r.status_code == 422


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_nan_and_infinity_give_422_not_500(alert, value):
    raw = (
        '{"plot_id":1,"sensor_id":1,"threshold_id":1,"measurement_id":1999999999,'
        '"measurement_value":' + value + ',"severity":"WARNING","message":"test"}'
    ).encode()
    r = alert.post("/alerts", content=raw, headers=JSON)
    assert r.status_code == 422


def test_resolve_flow_is_idempotent(make_alert, alert):
    r, _ = make_alert()
    alert_id = r.json()["id"]

    r1 = alert.patch(f"/alerts/{alert_id}/resolve")
    assert r1.status_code == 200
    resolved = r1.json()
    assert resolved["status"] == "RESOLVED"
    assert resolved["resolved_at"] is not None

    r2 = alert.patch(f"/alerts/{alert_id}/resolve")
    assert r2.status_code == 200
    assert r2.json()["status"] == "RESOLVED"
    assert r2.json()["resolved_at"] == resolved["resolved_at"]

    assert alert.get(f"/alerts/{alert_id}").json()["status"] == "RESOLVED"


def test_get_unknown_alert_gives_404(alert):
    assert alert.get("/alerts/999999999").status_code == 404


def test_resolve_unknown_alert_gives_404(alert):
    assert alert.patch("/alerts/999999999/resolve").status_code == 404


def test_filters_status_severity_plot(make_alert, alert):
    crit, _ = make_alert(severity="CRITICAL")
    warn, _ = make_alert(severity="WARNING")
    crit_id, warn_id = crit.json()["id"], warn.json()["id"]

    r = alert.get(
        "/alerts",
        params={"status": "OPEN", "severity": "CRITICAL", "plot_id": 1, "limit": 500},
    )
    assert r.status_code == 200
    items = r.json()
    assert all(
        a["status"] == "OPEN" and a["severity"] == "CRITICAL" and a["plot_id"] == 1
        for a in items
    )
    ids = {a["id"] for a in items}
    assert crit_id in ids
    assert warn_id not in ids


def test_resolved_filter_contains_resolved_alert(make_alert, alert):
    r, _ = make_alert()
    alert_id = r.json()["id"]
    assert alert.patch(f"/alerts/{alert_id}/resolve").status_code == 200

    items = alert.get(
        "/alerts", params={"status": "RESOLVED", "plot_id": 1, "limit": 500}
    ).json()
    assert all(a["status"] == "RESOLVED" for a in items)
    assert alert_id in {a["id"] for a in items}


def test_summary_is_consistent(make_alert, alert):
    make_alert(severity="CRITICAL")
    make_alert(severity="WARNING")
    r = alert.get("/alerts/summary")
    assert r.status_code == 200
    s = r.json()
    assert set(s) == {"total", "open", "resolved", "critical_open", "warning_open"}
    assert s["total"] == s["open"] + s["resolved"]
    assert s["critical_open"] + s["warning_open"] == s["open"]
    assert s["critical_open"] >= 1 and s["warning_open"] >= 1


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 501}, {"status": "DONE"}, {"severity": "URGENT"}],
    ids=["limit-0", "limit-501", "status-invalide", "severite-invalide"],
)
def test_invalid_query_parameters_give_422(alert, params):
    assert alert.get("/alerts", params=params).status_code == 422