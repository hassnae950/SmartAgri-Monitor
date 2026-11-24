"""Tests de panne automatises (chaos) : arretent de VRAIS conteneurs.

Exclus du pytest normal. Lancer avec :  pytest -m chaos -v
Chaque test redemarre toujours le service arrete (try/finally).
Les appels HTTP utilisent des connexions neuves (httpx.get) : un client
reutilise garderait une connexion morte vers le conteneur redemarre.
"""

import os
import subprocess
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

pytestmark = pytest.mark.chaos

ROOT = Path(__file__).resolve().parents[2]  # racine du depot (docker-compose.yml)
COLLECTION_URL = os.getenv("COLLECTION_URL", "http://localhost:8001").rstrip("/")
ANALYSIS_URL = os.getenv("ANALYSIS_URL", "http://localhost:8002").rstrip("/")
ALERT_URL = os.getenv("ALERT_URL", "http://localhost:8003").rstrip("/")


def compose(*args):
    return subprocess.run(
        ["docker", "compose", *args],
        cwd=ROOT, capture_output=True, text=True,
        encoding="utf-8", errors="replace", check=True,
    )


def get_json(url, path, **params):
    r = httpx.get(f"{url}{path}", params=params, timeout=5.0)
    r.raise_for_status()
    return r.json()


def is_healthy(url):
    try:
        return httpx.get(f"{url}/health", timeout=3.0).status_code == 200
    except httpx.HTTPError:
        return False


def wait_until(predicate, timeout, what):
    """Repete predicate() chaque seconde ; retourne sa valeur des qu'elle est vraie."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = predicate()
        except httpx.HTTPError:
            result = None
        if result:
            return result
        time.sleep(1.0)
    pytest.fail(f"Delai depasse ({timeout:.0f} s) : {what}")


@contextmanager
def service_stopped(name, url):
    """Arrete le service ; le redemarre TOUJOURS a la sortie et attend qu'il soit healthy."""
    compose("stop", name)
    try:
        yield
    finally:
        compose("start", name)
        wait_until(lambda: is_healthy(url), 90, f"{name} de nouveau healthy")


def alerts_for(measurement_id, plot_id=1):
    data = get_json(ALERT_URL, "/alerts", plot_id=plot_id, limit=500)
    return [a for a in data if a["measurement_id"] == measurement_id]


def simulator_logs(since):
    r = compose("logs", "sensor-simulator", "--since", since, "--no-color")
    return r.stdout + r.stderr


def test_alert_outage_no_loss_and_exactly_once(post_measurement):
    """Scenario 1 : arret d'Alert -> curseur bloque -> retour -> UNE alerte."""
    mid = None
    try:
        with service_stopped("alert-service", ALERT_URL):
            r = post_measurement(1, 77.7, "C")
            assert r.status_code == 201
            mid = r.json()["id"]

            # Analysis constate la panne d'Alert
            wait_until(
                lambda: get_json(ANALYSIS_URL, "/status")["alert_up"] is False,
                40, "Analysis signale alert_up = false",
            )
            # le curseur reste AVANT la mesure fautive : rien n'est perdu
            assert get_json(ANALYSIS_URL, "/status")["last_measurement_id"] < mid

            # isolation : Collection continue de fonctionner pendant la panne
            assert post_measurement(1, 22.0, "C").status_code == 201
            assert is_healthy(COLLECTION_URL)

        # Alert est revenu : Analysis rattrape et l'alerte apparait
        wait_until(lambda: alerts_for(mid), 60, "alerte creee apres le retour d'Alert")
        wait_until(
            lambda: get_json(ANALYSIS_URL, "/status")["last_measurement_id"] >= mid,
            60, "le curseur d'Analysis a rattrape la mesure",
        )
        found = alerts_for(mid)
        assert len(found) == 1  # exactement une fois
        assert found[0]["severity"] == "CRITICAL"
        assert found[0]["measurement_value"] == 77.7
    finally:
        if mid is not None:
            for a in alerts_for(mid):
                httpx.patch(f"{ALERT_URL}/alerts/{a['id']}/resolve", timeout=5.0)


def test_collection_outage_buffering_and_recovery():
    """Scenario 2 : arret de Collection -> tampon du simulateur -> retour sans perte."""
    before = get_json(COLLECTION_URL, "/measurements", limit=1)[0]["id"]
    since = (datetime.now(timezone.utc) - timedelta(seconds=10)).strftime("%Y-%m-%dT%H:%M:%SZ")

    with service_stopped("data-collection", COLLECTION_URL):
        wait_until(
            lambda: get_json(ANALYSIS_URL, "/status")["collection_up"] is False,
            40, "Analysis signale collection_up = false",
        )
        wait_until(
            lambda: "en attente" in simulator_logs(since),
            40, "le simulateur garde les mesures en attente (tampon)",
        )

    # Collection est revenu : le simulateur vide son tampon, Analysis reprend
    wait_until(
        lambda: "tampon vide" in simulator_logs(since),
        90, "le simulateur a vide son tampon",
    )
    wait_until(
        lambda: get_json(ANALYSIS_URL, "/status")["collection_up"] is True,
        40, "Analysis voit de nouveau Collection",
    )

    data = get_json(COLLECTION_URL, "/measurements", since_id=before, limit=1000)
    ids = [m["id"] for m in data]
    assert ids == sorted(ids) and len(set(ids)) == len(ids)
    pairs = [(m["sensor_id"], m["timestamp"]) for m in data]
    assert len(set(pairs)) == len(pairs)  # aucun doublon
    assert {m["sensor_id"] for m in data} == set(range(1, 10))  # les 9 capteurs ont des mesures