"""Configuration commune des tests (pytest).

Les tests sont en "boite noire" : ils appellent la stack deja lancee
(docker compose up -d) par HTTP. Les URLs sont surchargeables par variables
d'environnement.
"""

import os
from datetime import datetime, timedelta, timezone

import httpx
import pytest

COLLECTION_URL = os.getenv("COLLECTION_URL", "http://localhost:8001").rstrip("/")
ANALYSIS_URL = os.getenv("ANALYSIS_URL", "http://localhost:8002").rstrip("/")
ALERT_URL = os.getenv("ALERT_URL", "http://localhost:8003").rstrip("/")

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


@pytest.fixture(scope="session", autouse=True)
def stack_up():
    """Verifie que les 3 services repondent, sinon arrete avec un message clair."""
    for name, url in [
        ("Data Collection", COLLECTION_URL),
        ("Analysis", ANALYSIS_URL),
        ("Alert", ALERT_URL),
    ]:
        try:
            r = httpx.get(f"{url}/health", timeout=3.0)
            r.raise_for_status()
        except httpx.HTTPError as e:
            pytest.exit(
                f"{name} ne repond pas sur {url} ({e.__class__.__name__}). "
                "Lance d'abord la stack : docker compose up -d",
                returncode=2,
            )


@pytest.fixture(scope="session")
def collection():
    with httpx.Client(base_url=COLLECTION_URL, timeout=5.0) as client:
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