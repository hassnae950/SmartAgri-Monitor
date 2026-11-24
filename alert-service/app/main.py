"""
SmartAgri Monitor - Alert Service

- recoit les alertes envoyees par Analysis (POST /alerts), de facon IDEMPOTENTE
- permet de les lister, filtrer et resoudre

Documentation interactive : http://localhost:8003/docs
"""

from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from . import models, schemas
from .database import get_db

app = FastAPI(
    title="SmartAgri - Alert Service",
    version="1.0.0",
    description="Stocke et gere les alertes (anomalies detectees par Analysis).",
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
    return {"status": "ok", "service": "alert", "database": "up"}


def _find_by_measurement(db: Session, measurement_id: int):
    return db.scalar(
        select(models.Alert).where(models.Alert.measurement_id == measurement_id)
    )


@app.post("/alerts", response_model=schemas.AlertOut, status_code=201, tags=["Alerts"])
def create_alert(
    payload: schemas.AlertCreate, response: Response, db: Session = Depends(get_db)
):
    """Cree une alerte. Idempotent : si la mesure a deja une alerte, on la renvoie (200)."""
    existing = _find_by_measurement(db, payload.measurement_id)
    if existing is not None:
        response.status_code = 200
        return existing

    alert = models.Alert(
        plot_id=payload.plot_id,
        sensor_id=payload.sensor_id,
        threshold_id=payload.threshold_id,
        measurement_id=payload.measurement_id,
        measurement_value=payload.measurement_value,
        severity=payload.severity.value,
        message=payload.message,
        status="OPEN",
    )
    db.add(alert)
    try:
        db.commit()
    except IntegrityError:
        # deux envois simultanes pour la meme mesure : l'autre a gagne
        db.rollback()
        existing = _find_by_measurement(db, payload.measurement_id)
        if existing is None:
            raise
        response.status_code = 200
        return existing
    db.refresh(alert)
    return alert


@app.get("/alerts/summary", tags=["Alerts"])
def alerts_summary(db: Session = Depends(get_db)):
    """Compteurs pour le dashboard."""
    rows = db.execute(
        select(models.Alert.status, models.Alert.severity, func.count())
        .group_by(models.Alert.status, models.Alert.severity)
    ).all()
    out = {"total": 0, "open": 0, "resolved": 0, "critical_open": 0, "warning_open": 0}
    for st, sev, n in rows:
        out["total"] += n
        if st == "OPEN":
            out["open"] += n
            out["critical_open" if sev == "CRITICAL" else "warning_open"] += n
        else:
            out["resolved"] += n
    return out


@app.get("/alerts", response_model=list[schemas.AlertOut], tags=["Alerts"])
def list_alerts(
    status: schemas.AlertStatus | None = None,
    severity: schemas.Severity | None = None,
    plot_id: int | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    q = select(models.Alert)
    if status is not None:
        q = q.where(models.Alert.status == status.value)
    if severity is not None:
        q = q.where(models.Alert.severity == severity.value)
    if plot_id is not None:
        q = q.where(models.Alert.plot_id == plot_id)
    q = q.order_by(models.Alert.created_at.desc(), models.Alert.id.desc())
    return db.scalars(q.limit(limit).offset(offset)).all()


@app.get("/alerts/{alert_id}", response_model=schemas.AlertOut, tags=["Alerts"])
def get_alert(alert_id: int, db: Session = Depends(get_db)):
    alert = db.get(models.Alert, alert_id)
    if alert is None:
        raise HTTPException(404, f"Alerte {alert_id} introuvable")
    return alert


@app.patch("/alerts/{alert_id}/resolve", response_model=schemas.AlertOut, tags=["Alerts"])
def resolve_alert(alert_id: int, db: Session = Depends(get_db)):
    alert = db.get(models.Alert, alert_id)
    if alert is None:
        raise HTTPException(404, f"Alerte {alert_id} introuvable")
    if alert.status != "RESOLVED":
        alert.status = "RESOLVED"
        alert.resolved_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(alert)
    return alert