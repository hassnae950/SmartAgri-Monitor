"""Configuration commune des tests d'Analysis.

Tests UNITAIRES : pas de PostgreSQL, pas de reseau.
- la base analysis_db est remplacee par SQLite en memoire ;
- Data Collection et Alert sont remplaces par un faux client (FakeServices) qui
  permet de SIMULER des pannes (arret de Collection, arret d'Alert) en une ligne.
"""

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import analyzer, models
from app.database import Base, get_db
from app.main import app

# Seuils par defaut du projet (database/init/03-analysis-schema.sql)
DEFAULT_THRESHOLDS = [
    (1, "TEMPERATURE", 5.0, 40.0, "CRITICAL"),
    (2, "AIR_HUMIDITY", 30.0, 90.0, "WARNING"),
    (3, "SOIL_MOISTURE", 20.0, 80.0, "WARNING"),
]


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    with factory() as db:
        for tid, stype, lo, hi, sev in DEFAULT_THRESHOLDS:
            db.add(models.Threshold(id=tid, sensor_type=stype, min_value=lo, max_value=hi, severity=sev))
        db.commit()
    yield factory
    engine.dispose()


@pytest.fixture()
def client(session_factory):
    """Client HTTP de test. Pas de 'with' : la boucle d'analyse en arriere-plan ne demarre pas."""

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def reset_status():
    """analyzer.status est un dictionnaire global : on le remet a zero avant chaque test."""
    saved = dict(analyzer.status)
    analyzer.status.update(
        collection_up=None, alert_up=None, measurements_analyzed=0,
        alerts_sent=0, last_run_at=None, last_error=None,
    )
    yield
    analyzer.status.clear()
    analyzer.status.update(saved)


@pytest.fixture()
def analyzer_db(session_factory, monkeypatch):
    """Fait utiliser la base SQLite de test a analyzer.run_once()."""
    monkeypatch.setattr(analyzer, "SessionLocal", session_factory)
    return session_factory


class FakeResponse:
    def __init__(self, status_code=200, data=None):
        self.status_code = status_code
        self._data = data

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "erreur HTTP",
                request=httpx.Request("GET", "http://fake"),
                response=httpx.Response(self.status_code),
            )


class FakeServices:
    """Joue le role de Data Collection (GET) ET d'Alert Service (POST) pour l'analyseur.

    collection_up = False   -> Data Collection est arrete
    alert_mode              -> "up" | "down" (arrete) | "error500" | "reject" (refus 422)
    alerts                  -> alertes recues, UNE par measurement_id (comme la contrainte UNIQUE)
    """

    def __init__(self):
        self.measurements = []
        self.collection_up = True
        self.alert_mode = "up"
        self.alerts = {}
        self.get_params = []
        self.post_count = 0

    def add(self, mid, sensor_type, value, sensor_id=1, plot_id=1):
        self.measurements.append(
            {"id": mid, "sensor_id": sensor_id, "plot_id": plot_id,
             "sensor_type": sensor_type, "value": value}
        )

    def get(self, url, params=None):
        self.get_params.append(params)
        if not self.collection_up:
            raise httpx.ConnectError("Data Collection arrete")
        rows = sorted((m for m in self.measurements if m["id"] > params["since_id"]), key=lambda m: m["id"])
        return FakeResponse(200, rows[: params["limit"]])

    def post(self, url, json=None):
        self.post_count += 1
        if self.alert_mode == "down":
            raise httpx.ConnectError("Alert Service arrete")
        if self.alert_mode == "error500":
            return FakeResponse(500, {})
        if self.alert_mode == "reject":
            return FakeResponse(422, {})
        mid = json["measurement_id"]
        if mid in self.alerts:
            return FakeResponse(200, {})  # doublon : deja connu
        self.alerts[mid] = json
        return FakeResponse(201, {})


@pytest.fixture()
def fake():
    return FakeServices()


def read_cursor(session_factory):
    """Valeur actuelle du curseur last_measurement_id dans la base de test."""
    with session_factory() as db:
        state = db.get(models.AnalysisState, 1)
        return None if state is None else state.last_measurement_id
