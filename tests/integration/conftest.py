"""Fixtures specifiques aux tests d'integration (bout-en-bout)."""

import time

import pytest

POLL_SECONDS = 1.0


@pytest.fixture
def alerts_for(alert):
    """Retourne les alertes d'une mesure donnee (GET /alerts n'a pas de filtre measurement_id)."""

    def _alerts_for(measurement_id, plot_id):
        r = alert.get("/alerts", params={"plot_id": plot_id, "limit": 500})
        assert r.status_code == 200
        return [a for a in r.json() if a["measurement_id"] == measurement_id]

    return _alerts_for


@pytest.fixture
def wait_for_alert(alert, alerts_for):
    """Attend qu'une alerte existe pour la mesure ; la RESOUT en fin de test."""
    found = []

    def _wait(measurement_id, plot_id, timeout=30.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            matches = alerts_for(measurement_id, plot_id)
            if matches:
                found.extend(a["id"] for a in matches)
                return matches
            time.sleep(POLL_SECONDS)
        pytest.fail(f"Aucune alerte pour la mesure {measurement_id} apres {timeout:.0f} s")

    yield _wait

    for alert_id in found:
        alert.patch(f"/alerts/{alert_id}/resolve")


@pytest.fixture
def wait_until_analyzed(analysis):
    """Attend que le curseur d'Analysis ait atteint la mesure (= elle a ete analysee)."""

    def _wait(measurement_id, timeout=30.0):
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            last = analysis.get("/status").json()["last_measurement_id"]
            if last >= measurement_id:
                return
            time.sleep(POLL_SECONDS)
        pytest.fail(
            f"Analysis n'a pas atteint la mesure {measurement_id} en {timeout:.0f} s "
            f"(curseur = {last})"
        )

    return _wait