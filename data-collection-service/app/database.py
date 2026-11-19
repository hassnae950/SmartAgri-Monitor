"""Connexion a PostgreSQL (collection_db)."""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://smartagri:smartagri_dev_pwd@localhost:5433/collection_db",
)

# pool_pre_ping : verifie que la connexion est vivante avant de l'utiliser
# connect_timeout : si la base est down, on echoue vite (3 s) au lieu d'attendre
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=10,
    connect_args={"connect_timeout": 3},
)

SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """Donne une session a chaque requete, puis la ferme."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()