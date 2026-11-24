"""
SmartAgri Monitor - Analysis Service

- boucle d'analyse en arriere-plan (voir analyzer.py)
- API pour configurer les seuils et voir l'etat de l'analyse

Documentation interactive : http://localhost:8002/docs
"""

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from . import analyzer, models, schemas
from .database import get_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop = threading.Event()
    thread = threading.Thread(target=analyzer.loop, args=(stop,), daemon=True)
    thread.start()
    yield
    stop.set()


app = FastAPI(
    title="SmartAgri - Analysis Service",
    version="1.0.0",
    description="Detecte les anomalies en comparant les mesures aux seuils.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
    """422 propre pour un JSON invalide.

    Sans ce handler, NaN / Infinity dans le JSON provoquait une erreur 500 : FastAPI
    recopie la valeur fautive ("input") dans la reponse, et NaN n'est pas serialisable
    en JSON. On retire donc "input" et on garde le reste (champ, message).
    """
    errors = [{k: v for k, v in e.items() if k != "input"} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


@app.exception_handler(OperationalError)
async def database_down_handler(request, exc):
    return JSONResponse(status_code=503, content={"detail": "Base de donnees indisponible"})


@app.get("/health", tags=["Health"])
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "analysis", "database": "up"}


@app.get("/status", tags=["Status"])
def get_status(db: Session = Depends(get_db)):
    """Etat de l'analyse : curseur, services joignables, compteurs."""
    state = db.get(models.AnalysisState, 1)
    return {
        "last_measurement_id": state.last_measurement_id if state else 0,
        **analyzer.status,
    }


@app.get("/thresholds", response_model=list[schemas.ThresholdOut], tags=["Thresholds"])
def list_thresholds(db: Session = Depends(get_db)):
    return db.scalars(select(models.Threshold).order_by(models.Threshold.id)).all()


@app.post("/thresholds", response_model=schemas.ThresholdOut, status_code=201, tags=["Thresholds"])
def create_threshold(payload: schemas.ThresholdCreate, db: Session = Depends(get_db)):
    t = models.Threshold(
        sensor_type=payload.sensor_type.value,
        min_value=payload.min_value,
        max_value=payload.max_value,
        severity=payload.severity.value,
        plot_id=payload.plot_id,
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


@app.put("/thresholds/{threshold_id}", response_model=schemas.ThresholdOut, tags=["Thresholds"])
def update_threshold(threshold_id: int, payload: schemas.ThresholdUpdate, db: Session = Depends(get_db)):
    t = db.get(models.Threshold, threshold_id)
    if t is None:
        raise HTTPException(404, f"Seuil {threshold_id} introuvable")
    data = payload.model_dump(exclude_unset=True)
    if "severity" in data and data["severity"] is not None:
        data["severity"] = data["severity"].value
    for field, value in data.items():
        if value is not None:
            setattr(t, field, value)
    if t.min_value >= t.max_value:
        db.rollback()
        raise HTTPException(422, "min_value doit etre inferieur a max_value")
    db.commit()
    db.refresh(t)
    return t