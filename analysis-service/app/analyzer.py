"""
Boucle d'analyse : lit les nouvelles mesures chez Data Collection (via API),
les compare aux seuils, envoie les anomalies a l'Alert Service.

Garanties (tolerance aux pannes) :
- le curseur (last_measurement_id) n'avance qu'APRES envoi reussi de l'alerte
- Collection ou Alert indisponible -> on reessaie au cycle suivant, rien n'est perdu
- apres un redemarrage, on reprend depuis le curseur (rattrapage)
- Alert ignore les doublons (measurement_id UNIQUE) -> retry sans risque
"""

import logging
import os
from datetime import datetime, timezone

import httpx
from sqlalchemy import select

from . import models
from .database import SessionLocal

log = logging.getLogger("analysis")

COLLECTION_URL = os.getenv("COLLECTION_URL", "http://localhost:8001").rstrip("/")
ALERT_URL = os.getenv("ALERT_URL", "http://localhost:8003").rstrip("/")
INTERVAL = float(os.getenv("ANALYSIS_INTERVAL_SECONDS", "5"))
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "200"))
HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "3"))

# Etat visible par GET /status
status = {
    "collection_up": None,
    "alert_up": None,
    "measurements_analyzed": 0,
    "alerts_sent": 0,
    "last_run_at": None,
    "last_error": None,
}

UNITS = {"TEMPERATURE": "C", "AIR_HUMIDITY": "%", "SOIL_MOISTURE": "%"}


def pick_threshold(thresholds, m):
    """Seuil specifique a la parcelle s'il existe, sinon seuil global."""
    candidates = [t for t in thresholds if t.sensor_type == m["sensor_type"]]
    for t in candidates:
        if t.plot_id == m["plot_id"]:
            return t
    for t in candidates:
        if t.plot_id is None:
            return t
    return None


def send_alert(client, m, th):
    """Retourne 'ok', 'retry' (Alert indisponible) ou 'rejected' (4xx)."""
    unit = UNITS.get(m["sensor_type"], "")
    direction = "trop bas" if m["value"] < th.min_value else "trop haut"
    payload = {
        "plot_id": m["plot_id"],
        "sensor_id": m["sensor_id"],
        "threshold_id": th.id,
        "measurement_id": m["id"],
        "measurement_value": m["value"],
        "severity": th.severity,
        "message": (
            f"{m['sensor_type']} {direction} : {m['value']} {unit} "
            f"(seuils {th.min_value} a {th.max_value}) - "
            f"parcelle {m['plot_id']}, capteur {m['sensor_id']}"
        ),
    }
    try:
        r = client.post(f"{ALERT_URL}/alerts", json=payload)
    except httpx.HTTPError as e:
        status["alert_up"] = False
        status["last_error"] = f"Alert Service indisponible ({e.__class__.__name__})"
        log.warning("Alert Service indisponible : on reessaiera (curseur inchange)")
        return "retry"

    if r.status_code >= 500:
        status["alert_up"] = False
        status["last_error"] = f"Alert Service erreur {r.status_code}"
        return "retry"

    status["alert_up"] = True
    if r.status_code in (200, 201, 409):  # 200/409 = doublon deja enregistre
        if (status["last_error"] or "").startswith("Alert"):
            status["last_error"] = None
        return "ok"
    log.error("Alert refuse la mesure %s (HTTP %s)", m["id"], r.status_code)
    return "rejected"


def run_once(client):
    """Un cycle d'analyse. Retourne le nombre de mesures traitees."""
    with SessionLocal() as db:
        state = db.get(models.AnalysisState, 1)
        if state is None:
            state = models.AnalysisState(id=1, last_measurement_id=0)
            db.add(state)
            db.commit()
        cursor = state.last_measurement_id

        try:
            r = client.get(
                f"{COLLECTION_URL}/measurements",
                params={"since_id": cursor, "limit": BATCH_SIZE},
            )
            r.raise_for_status()
            measurements = r.json()
            status["collection_up"] = True
            if (status["last_error"] or "").startswith("Collection"):
                status["last_error"] = None
        except httpx.HTTPError as e:
            status["collection_up"] = False
            status["last_error"] = f"Collection indisponible ({e.__class__.__name__})"
            log.warning("Data Collection indisponible : on reessaiera")
            return 0

        if not measurements:
            return 0

        thresholds = list(db.scalars(select(models.Threshold)))
        last_ok = cursor
        processed = 0

        for m in measurements:  # ordre croissant d'id
            th = pick_threshold(thresholds, m)
            if th is not None and not (th.min_value <= m["value"] <= th.max_value):
                outcome = send_alert(client, m, th)
                if outcome == "retry":
                    break  # on s'arrete ICI : le curseur n'avance pas au-dela
                if outcome == "ok":
                    status["alerts_sent"] += 1
            last_ok = m["id"]
            processed += 1
            status["measurements_analyzed"] += 1

        if last_ok > cursor:
            state.last_measurement_id = last_ok
            state.updated_at = datetime.now(timezone.utc)
            db.commit()
        return processed


def loop(stop_event):
    log.info("Analyse demarree (Collection=%s, Alert=%s)", COLLECTION_URL, ALERT_URL)
    with httpx.Client(timeout=HTTP_TIMEOUT) as client:
        while not stop_event.is_set():
            try:
                n = run_once(client)
            except Exception as e:  # ex. base analysis_db injoignable
                n = 0
                status["last_error"] = f"Erreur interne : {e.__class__.__name__}"
                log.exception("Erreur dans le cycle d'analyse")
            status["last_run_at"] = datetime.now(timezone.utc).isoformat()
            if n < BATCH_SIZE:  # sinon il reste du retard : on enchaine
                stop_event.wait(INTERVAL)