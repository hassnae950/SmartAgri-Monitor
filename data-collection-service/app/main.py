"""
SmartAgri Monitor - Data Collection Service

Responsabilites :
  - gerer les parcelles et les capteurs
  - recevoir les mesures (POST /measurements), les VALIDER, les STOCKER
  - fournir les mesures aux autres services (Analysis, Dashboard)

Documentation interactive : http://localhost:8001/docs
"""

import os
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, aliased

from . import models, schemas
from .database import get_db

app = FastAPI(
    title="SmartAgri - Data Collection Service",
    version="1.0.0",
    description="Recoit, valide et stocke les mesures des capteurs (simules).",
)

# CORS : autorise le dashboard React (navigateur) a appeler cette API
origins = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",")
app.add_middleware(
    CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"]
)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
    """Reponse 422 propre pour un JSON invalide.

    Sans ce handler, une valeur NaN / Infinity dans le JSON provoquait une erreur 500 :
    FastAPI recopie la valeur fautive ("input") dans la reponse, et NaN n'est pas
    serialisable en JSON. On retire donc "input" et on garde le reste (champ, message).
    """
    errors = [{k: v for k, v in e.items() if k != "input"} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


@app.exception_handler(OperationalError)
async def database_down_handler(request, exc):
    """Si PostgreSQL est injoignable, on repond proprement 503 au lieu de planter."""
    return JSONResponse(status_code=503, content={"detail": "Base de donnees indisponible"})


# Regles de validation : valeurs PHYSIQUEMENT possibles par type de capteur.
# (Une valeur anormale mais possible, ex. 48 C, est ACCEPTEE : c'est le travail
#  du service d'analyse de la detecter. Ici on rejette seulement l'impossible.)
VALID_RANGES = {
    "TEMPERATURE": (-50.0, 80.0, "C"),
    "AIR_HUMIDITY": (0.0, 100.0, "%"),
    "SOIL_MOISTURE": (0.0, 100.0, "%"),
}
MAX_FUTURE = timedelta(minutes=5)


def measurement_out(m: models.Measurement, plot_id: int, sensor_type: str) -> schemas.MeasurementOut:
    return schemas.MeasurementOut(
        id=m.id,
        sensor_id=m.sensor_id,
        plot_id=plot_id,
        sensor_type=sensor_type,
        value=m.value,
        unit=m.unit,
        timestamp=m.timestamp,
    )


# ============================== Sante ==============================
@app.get("/health", tags=["Health"])
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "data-collection", "database": "up"}


# ============================ Parcelles ============================
@app.post("/plots", response_model=schemas.PlotOut, status_code=201, tags=["Plots"])
def create_plot(payload: schemas.PlotCreate, db: Session = Depends(get_db)):
    plot = models.Plot(**payload.model_dump())
    db.add(plot)
    db.commit()
    db.refresh(plot)
    return plot


@app.get("/plots", response_model=list[schemas.PlotOut], tags=["Plots"])
def list_plots(db: Session = Depends(get_db)):
    return db.scalars(select(models.Plot).order_by(models.Plot.id)).all()


@app.get("/plots/{plot_id}", response_model=schemas.PlotOut, tags=["Plots"])
def get_plot(plot_id: int, db: Session = Depends(get_db)):
    plot = db.get(models.Plot, plot_id)
    if plot is None:
        raise HTTPException(404, f"Parcelle {plot_id} introuvable")
    return plot


@app.put("/plots/{plot_id}", response_model=schemas.PlotOut, tags=["Plots"])
def update_plot(plot_id: int, payload: schemas.PlotUpdate, db: Session = Depends(get_db)):
    plot = db.get(models.Plot, plot_id)
    if plot is None:
        raise HTTPException(404, f"Parcelle {plot_id} introuvable")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(plot, field, value)
    db.commit()
    db.refresh(plot)
    return plot


@app.delete("/plots/{plot_id}", status_code=204, tags=["Plots"])
def delete_plot(plot_id: int, db: Session = Depends(get_db)):
    plot = db.get(models.Plot, plot_id)
    if plot is None:
        raise HTTPException(404, f"Parcelle {plot_id} introuvable")
    db.delete(plot)  # les capteurs et mesures sont supprimes par PostgreSQL (CASCADE)
    db.commit()
    return Response(status_code=204)


# ============================ Capteurs =============================
@app.post("/sensors", response_model=schemas.SensorOut, status_code=201, tags=["Sensors"])
def create_sensor(payload: schemas.SensorCreate, db: Session = Depends(get_db)):
    if db.get(models.Plot, payload.plot_id) is None:
        raise HTTPException(404, f"Parcelle {payload.plot_id} introuvable")
    sensor = models.Sensor(
        plot_id=payload.plot_id, type=payload.type.value, is_simulated=payload.is_simulated
    )
    db.add(sensor)
    db.commit()
    db.refresh(sensor)
    return sensor


@app.get("/sensors", response_model=list[schemas.SensorOut], tags=["Sensors"])
def list_sensors(plot_id: int | None = None, db: Session = Depends(get_db)):
    q = select(models.Sensor).order_by(models.Sensor.id)
    if plot_id is not None:
        q = q.where(models.Sensor.plot_id == plot_id)
    return db.scalars(q).all()


@app.get("/sensors/{sensor_id}", response_model=schemas.SensorOut, tags=["Sensors"])
def get_sensor(sensor_id: int, db: Session = Depends(get_db)):
    sensor = db.get(models.Sensor, sensor_id)
    if sensor is None:
        raise HTTPException(404, f"Capteur {sensor_id} introuvable")
    return sensor


@app.delete("/sensors/{sensor_id}", status_code=204, tags=["Sensors"])
def delete_sensor(sensor_id: int, db: Session = Depends(get_db)):
    sensor = db.get(models.Sensor, sensor_id)
    if sensor is None:
        raise HTTPException(404, f"Capteur {sensor_id} introuvable")
    db.delete(sensor)
    db.commit()
    return Response(status_code=204)


# ============================= Mesures =============================
@app.post("/measurements", response_model=schemas.MeasurementOut, status_code=201, tags=["Measurements"])
def create_measurement(payload: schemas.MeasurementIn, db: Session = Depends(get_db)):
    """Recoit une mesure, la valide, la stocke."""
    sensor = db.get(models.Sensor, payload.sensor_id)
    if sensor is None:
        raise HTTPException(404, f"Capteur {payload.sensor_id} introuvable")

    low, high, expected_unit = VALID_RANGES[sensor.type]
    if payload.unit != expected_unit:
        raise HTTPException(422, f"Unite invalide pour {sensor.type} : '{expected_unit}' attendu")
    if not low <= payload.value <= high:
        raise HTTPException(422, f"Valeur {payload.value} impossible pour {sensor.type} ({low} a {high})")

    ts = payload.timestamp
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    if ts > datetime.now(timezone.utc) + MAX_FUTURE:
        raise HTTPException(422, "Timestamp dans le futur")

    m = models.Measurement(sensor_id=payload.sensor_id, value=payload.value, unit=payload.unit, timestamp=ts)
    db.add(m)
    db.commit()
    db.refresh(m)
    return measurement_out(m, sensor.plot_id, sensor.type)


@app.get("/measurements", response_model=list[schemas.MeasurementOut], tags=["Measurements"])
def list_measurements(
    sensor_id: int | None = None,
    plot_id: int | None = None,
    since_id: int | None = Query(None, ge=0, description="Mesures dont l'id est > since_id (utilise par Analysis)"),
    since: datetime | None = Query(None, description="Mesures plus recentes que cette date"),
    limit: int = Query(100, ge=1, le=1000),
    order: str | None = Query(None, pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    """Liste des mesures. Avec since_id : ordre croissant (lecture 'au fil de l'eau')."""
    q = (
        select(models.Measurement, models.Sensor.plot_id, models.Sensor.type)
        .join(models.Sensor, models.Sensor.id == models.Measurement.sensor_id)
    )
    if sensor_id is not None:
        q = q.where(models.Measurement.sensor_id == sensor_id)
    if plot_id is not None:
        q = q.where(models.Sensor.plot_id == plot_id)
    if since_id is not None:
        q = q.where(models.Measurement.id > since_id)
    if since is not None:
        q = q.where(models.Measurement.timestamp >= since)

    if order is None:
        order = "asc" if since_id is not None else "desc"
    q = q.order_by(models.Measurement.id.asc() if order == "asc" else models.Measurement.id.desc())

    rows = db.execute(q.limit(limit)).all()
    return [measurement_out(m, pid, stype) for m, pid, stype in rows]


@app.get("/measurements/latest", response_model=list[schemas.MeasurementOut], tags=["Measurements"])
def latest_measurements(plot_id: int | None = None, db: Session = Depends(get_db)):
    """Derniere mesure de chaque capteur (pour l'affichage temps reel du dashboard).

    Pour chaque capteur, on cherche SA derniere mesure (LIMIT 1) au lieu de trier toute
    la table : le cout ne depend plus du nombre de mesures stockees.
    """
    m2 = aliased(models.Measurement)
    latest_id = (
        select(m2.id)
        .where(m2.sensor_id == models.Sensor.id)
        .order_by(m2.id.desc())
        .limit(1)
        .correlate(models.Sensor)
        .scalar_subquery()
    )
    q = (
        select(models.Measurement, models.Sensor.plot_id, models.Sensor.type)
        .select_from(models.Sensor)
        .join(models.Measurement, models.Measurement.id == latest_id)
        .order_by(models.Sensor.id)
    )
    if plot_id is not None:
        q = q.where(models.Sensor.plot_id == plot_id)
    rows = db.execute(q).all()
    return [measurement_out(m, pid, stype) for m, pid, stype in rows]


# =========================== Statistiques ===========================
@app.get("/stats", response_model=list[schemas.SensorStats], tags=["Stats"])
def stats(
    plot_id: int | None = None,
    minutes: int = Query(60, ge=1, le=10080, description="Fenetre de temps"),
    db: Session = Depends(get_db),
):
    """Min / max / moyenne par capteur sur les X dernieres minutes."""
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    q = (
        select(
            models.Sensor.id,
            models.Sensor.plot_id,
            models.Sensor.type,
            func.count(models.Measurement.id),
            func.min(models.Measurement.value),
            func.max(models.Measurement.value),
            func.avg(models.Measurement.value),
        )
        .join(models.Measurement, models.Measurement.sensor_id == models.Sensor.id)
        .where(models.Measurement.timestamp >= since)
        .group_by(models.Sensor.id)
        .order_by(models.Sensor.id)
    )
    if plot_id is not None:
        q = q.where(models.Sensor.plot_id == plot_id)

    return [
        schemas.SensorStats(
            sensor_id=sid, plot_id=pid, sensor_type=stype,
            count=cnt, min=mn, max=mx, avg=round(avg, 2),
        )
        for sid, pid, stype, cnt, mn, mx, avg in db.execute(q).all()
    ]