"""Configuration commune des tests d'Alert Service (SQLite en memoire, pas de PostgreSQL)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False)
    engine.dispose()


@pytest.fixture()
def client(session_factory):
    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def alert_payload(measurement_id=1, **overrides):
    """Alerte telle que l'envoie Analysis."""
    payload = {
        "plot_id": 1,
        "sensor_id": 1,
        "threshold_id": 1,
        "measurement_id": measurement_id,
        "measurement_value": 55.0,
        "severity": "CRITICAL",
        "message": "TEMPERATURE trop haut : 55.0 C (seuils 5.0 a 40.0) - parcelle 1, capteur 1",
    }
    payload.update(overrides)
    return payload


def create(client, measurement_id=1, **overrides):
    r = client.post("/alerts", json=alert_payload(measurement_id, **overrides))
    assert r.status_code == 201, r.text
    return r.json()
