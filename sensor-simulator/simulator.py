"""
SmartAgri Monitor - Sensor Simulator

Simule des capteurs agricoles (temperature, humidite de l'air, humidite du sol)
et envoie les mesures au Data Collection Service par HTTP (REST/JSON).

TOUTES LES VALEURS SONT SIMULEES (aucun materiel reel).

Exemples :
    python simulator.py --dry-run --count 2     # affiche sans envoyer
    python simulator.py                         # envoie vers COLLECTION_URL
"""

import argparse
import json
import math
import os
import random
import time
import urllib.error
import urllib.request
from collections import deque
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Configuration (modifiable par variables d'environnement)
# ---------------------------------------------------------------------------
COLLECTION_URL = os.getenv("COLLECTION_URL", "http://localhost:8001")
INTERVAL_SECONDS = float(os.getenv("INTERVAL_SECONDS", "5"))
ANOMALY_PROBABILITY = float(os.getenv("ANOMALY_PROBABILITY", "0.05"))
DAY_SECONDS = float(os.getenv("DAY_SECONDS", "600"))  # 1 "jour" simule = 10 min
BUFFER_MAX = int(os.getenv("BUFFER_MAX", "1000"))
HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "3"))

# Les 9 capteurs inseres dans collection_db (database/init/02-collection-schema.sql)
# (sensor_id, plot_id, type)
SENSORS = [
    (1, 1, "TEMPERATURE"), (2, 1, "AIR_HUMIDITY"), (3, 1, "SOIL_MOISTURE"),
    (4, 2, "TEMPERATURE"), (5, 2, "AIR_HUMIDITY"), (6, 2, "SOIL_MOISTURE"),
    (7, 3, "TEMPERATURE"), (8, 3, "AIR_HUMIDITY"), (9, 3, "SOIL_MOISTURE"),
]

# Comportement normal de chaque type de capteur
#   mean/amplitude : valeur moyenne et variation sur un "jour"
#   cycle_sign     : +1 = monte en journee (temperature), -1 = descend (humidite air)
#   noise          : petit bruit aleatoire
#   anomaly_ranges : valeurs hors seuils utilisees pour les anomalies injectees
PROFILES = {
    "TEMPERATURE": {
        "unit": "C", "mean": 24.0, "amplitude": 6.0, "cycle_sign": 1, "noise": 0.4,
        "lo": -10.0, "hi": 60.0, "anomaly_ranges": [(42.0, 52.0), (-5.0, 3.0)],
    },
    "AIR_HUMIDITY": {
        "unit": "%", "mean": 60.0, "amplitude": 15.0, "cycle_sign": -1, "noise": 1.5,
        "lo": 0.0, "hi": 100.0, "anomaly_ranges": [(93.0, 100.0), (5.0, 25.0)],
    },
    "SOIL_MOISTURE": {
        "unit": "%", "mean": 50.0, "amplitude": 5.0, "cycle_sign": -1, "noise": 0.3,
        "lo": 0.0, "hi": 100.0, "anomaly_ranges": [(5.0, 17.0), (85.0, 98.0)],
    },
}


def now_iso():
    return datetime.now(timezone.utc).isoformat()


class SimulatedSensor:
    """Un capteur simule qui produit des valeurs realistes."""

    def __init__(self, sensor_id, plot_id, sensor_type):
        self.sensor_id = sensor_id
        self.plot_id = plot_id
        self.type = sensor_type
        self.profile = PROFILES[sensor_type]
        # Petit decalage propre a chaque capteur pour que les parcelles different
        self.offset = random.uniform(-2.0, 2.0)

    def read(self):
        """Retourne (mesure, est_anomalie)."""
        p = self.profile
        is_anomaly = random.random() < ANOMALY_PROBABILITY

        if is_anomaly:
            low, high = random.choice(p["anomaly_ranges"])
            value = random.uniform(low, high)
        else:
            angle = (time.time() / DAY_SECONDS) * 2 * math.pi
            value = (
                p["mean"] + self.offset
                + p["cycle_sign"] * p["amplitude"] * math.sin(angle)
                + random.gauss(0, p["noise"])
            )

        value = round(max(p["lo"], min(p["hi"], value)), 2)
        measurement = {
            "sensor_id": self.sensor_id,
            "value": value,
            "unit": p["unit"],
            "timestamp": now_iso(),
        }
        return measurement, is_anomaly


class Sender:
    """Envoie les mesures au Data Collection Service.

    Si le service est indisponible, les mesures sont gardees dans un tampon
    (buffer) et renvoyees des qu'il revient. C'est notre gestion de panne cote
    simulateur.
    """

    def __init__(self, base_url):
        self.url = base_url.rstrip("/") + "/measurements"
        self.buffer = deque(maxlen=BUFFER_MAX)
        self.service_up = True

    def post(self, measurement):
        """Retourne 'ok', 'retry' (service indisponible) ou 'rejected' (donnee refusee)."""
        data = json.dumps(measurement).encode("utf-8")
        req = urllib.request.Request(
            self.url, data=data, headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT):
                return "ok"
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500:
                print(f"  ! mesure refusee par le service (HTTP {e.code}) : {measurement}")
                return "rejected"
            return "retry"
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            return "retry"

    def flush(self):
        """Essaie d'envoyer tout le tampon, dans l'ordre."""
        sent = 0
        while self.buffer:
            result = self.post(self.buffer[0])
            if result == "retry":
                if self.service_up:
                    print("  ! Data Collection indisponible : les mesures sont gardees en attente")
                self.service_up = False
                break
            self.buffer.popleft()  # 'ok' ou 'rejected' : on retire du tampon
            if result == "ok":
                sent += 1
        else:
            if not self.service_up:
                print("  * Data Collection est de retour : tampon vide")
            self.service_up = True
        return sent


def main():
    parser = argparse.ArgumentParser(description="Simulateur de capteurs SmartAgri")
    parser.add_argument("--dry-run", action="store_true", help="affiche les mesures sans les envoyer")
    parser.add_argument("--count", type=int, default=0, help="nombre de cycles (0 = infini)")
    parser.add_argument("--url", default=COLLECTION_URL, help="URL du Data Collection Service")
    args = parser.parse_args()

    sensors = [SimulatedSensor(*s) for s in SENSORS]
    sender = Sender(args.url)

    print("=== SmartAgri Sensor Simulator (valeurs SIMULEES) ===")
    print(f"Capteurs : {len(sensors)} | intervalle : {INTERVAL_SECONDS}s | "
          f"cible : {'(dry-run)' if args.dry_run else sender.url}")
    print("Ctrl+C pour arreter\n")

    cycle = 0
    try:
        while args.count == 0 or cycle < args.count:
            cycle += 1
            print(f"--- cycle {cycle} ---")
            for s in sensors:
                m, is_anomaly = s.read()
                flag = "  <-- ANOMALIE INJECTEE" if is_anomaly else ""
                print(f"  parcelle {s.plot_id} | capteur {s.sensor_id} {s.type:<13} "
                      f"= {m['value']:>6} {m['unit']}{flag}")
                if not args.dry_run:
                    sender.buffer.append(m)
            if not args.dry_run:
                sender.flush()
                if sender.buffer:
                    print(f"  (en attente : {len(sender.buffer)} mesures)")
            if args.count == 0 or cycle < args.count:
                time.sleep(INTERVAL_SECONDS)
    except KeyboardInterrupt:
        print("\nArret du simulateur.")


if __name__ == "__main__":
    main()