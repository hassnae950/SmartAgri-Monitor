"""Configuration commune des tests de Data Collection.

Ces tests sont des tests UNITAIRES : ils n'ont pas besoin de PostgreSQL ni de Docker Compose.
On remplace la base par une base SQLite en memoire (dependency_overrides de FastAPI), donc
les tests sont rapides et ne touchent jamais aux vraies donnees.

Limite connue : GET /measurements/latest utilise DISTINCT ON (propre a PostgreSQL) ; il est
teste plus tard, dans les tests d'integration (Phase 11.3), avec la vraie base.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.database import Base, get_db
from app.main import app


@compiles(BigInteger, "sqlite")
def _bigint_as_integer_on_sqlite(type_, compiler, **kw):
    # SQLite n'auto-incremente que les colonnes INTEGER PRIMARY KEY
    return "INTEGER"


@pytest.fixture()
def session_factory():
    """Base SQLite en memoire, vide et neuve pour CHAQUE test, avec 1 parcelle et 3 capteurs."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # une seule connexion partagee = la meme base en memoire
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)

    with factory() as db:
        db.add(models.Plot(id=1, name="Parcelle test"))
        db.add_all(
            [
                models.Sensor(id=1, plot_id=1, type="TEMPERATURE"),
                models.Sensor(id=2, plot_id=1, type="AIR_HUMIDITY"),
                models.Sensor(id=3, plot_id=1, type="SOIL_MOISTURE"),
            ]
        )
        db.commit()

    yield factory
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
