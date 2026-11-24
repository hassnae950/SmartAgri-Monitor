"""Configuration commune des tests (pytest).

Les tests sont en "boite noire" : ils appellent la stack deja lancee
(docker compose up -d) par HTTP. Les URLs sont surchargeables par variables
d'environnement.
"""

import os
import random
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest

COLLECTION_URL = os.getenv("COLLECTION_URL", "http://localhost:8001").rstrip("/")
ANALYSIS_URL = os.getenv("ANALYSIS_URL", "http://localhost:8002").rstrip("/")
ALERT_URL = os.getenv("ALERT_URL", "http://localhost:8003").rstrip("/")
STACK_WAIT_SECONDS = float(os.getenv("STACK_WAIT_SECONDS", "30"))

# Jeu de donnees initial : 3 parcelles x 3 capteurs (ids 1 a 9).
# Valeurs "normales" = dans les seuils par defaut (aucune alerte declenchee).
_TYPES = [
    ("TEMPERATURE", "C", 22.0),
    ("AIR_HUMIDITY", "%", 60.0),
    ("SOIL_MOISTURE", "%", 50.0),
]
SENSORS = {
    (plot - 1) * 3 + i + 1: {"plot_id": plot, "type": t, "unit": u, "normal": v}
    for plot in (1, 2, 3)
    for i, (t, u, v) in enumerate(_TYPES)
}


def _wait_for(name, url):
    """Attend (jusqu'a STACK_WAIT_SECONDS) que GET /health reponde 200."""
    deadline = time.monotonic() + STACK_WAIT_SECONDS
    last = "aucune reponse"
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{url}/health", timeout=3.0)
            if r.status_code == 200:
                return
            last = f"HTTP {r.status_code}"
        except httpx.HTTPError as e:
            last = e.__class__.__name__
        time.sleep(1.0)
    pytest.exit(
        f"{name} ne repond pas sur {url} apres {STACK_WAIT_SECONDS:.0f} s ({last}). "
        "Lance la stack : docker compose up -d (puis verifie docker compose ps)",
        returncode=2,
    )


@pytest.fixture(scope="session", autouse=True)
def stack_up():
    for name, url in [
        ("Data Collection", COLLECTION_URL),
        ("Analysis", ANALYSIS_URL),
        ("Alert", ALERT_URL),
    ]:
        _wait_for(name, url)


@pytest.fixture(scope="session")
def collection():
    with httpx.Client(base_url=COLLECTION_URL, timeout=5.0) as client:
        yield client


@pytest.fixture(scope="session")
def alert():
    with httpx.Client(base_url=ALERT_URL, timeout=5.0) as client:
        yield client


@pytest.fixture(scope="session")
def analysis():
    with httpx.Client(base_url=ANALYSIS_URL, timeout=5.0) as client:
        yield client


@pytest.fixture(scope="session")
def sensors():
    return SENSORS


@pytest.fixture
def post_measurement(collection):
    """Retourne une fonction qui envoie une mesure a Data Collection."""

    def _post(sensor_id=1, value=22.0, unit="C", offset_seconds=0):
        ts = datetime.now(timezone.utc) + timedelta(seconds=offset_seconds)
        body = {
            "sensor_id": sensor_id,
            "value": value,
            "unit": unit,
            "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        return collection.post("/measurements", json=body)

    return _post


@pytest.fixture
def make_alert(alert):
    """Cree une alerte de test (measurement_id aleatoire) et la RESOUT en fin de test.

    Retourne (reponse, corps_envoye). Passer measurement_id=... pour renvoyer
    la meme mesure (test d'idempotence).
    """
    created = []

    def _make(severity="WARNING", plot_id=1, value=55.0, measurement_id=None):
        mid = measurement_id or random.randint(1_000_000_000, 2_000_000_000)
        body = {
            "plot_id": plot_id,
            "sensor_id": 1,
            "threshold_id": 1,
            "measurement_id": mid,
            "measurement_value": value,
            "severity": severity,
            "message": "TEST pytest - alerte de test",
        }
        r = alert.post("/alerts", json=body)
        if r.status_code in (200, 201):
            created.append(r.json()["id"])
        return r, body

    yield _make

    for alert_id in created:
        alert.patch(f"/alerts/{alert_id}/resolve")