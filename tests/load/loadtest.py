"""Test de charge SmartAgri Monitor : POST /measurements (ecriture) ou GET /measurements/latest (lecture).

Usage (depuis la racine du projet, stack lancee, simulateur ARRETE) :
    python tests\\load\\loadtest.py                          # POST, paliers 1,5,10,20,50 x 30 s
    python tests\\load\\loadtest.py --endpoint latest        # lecture
    python tests\\load\\loadtest.py --levels 1 --duration 5  # essai rapide

Pour chaque palier : debit (req/s), latences p50/p95/p99, erreurs, retard maximal d'Analysis
(nombre de mesures stockees mais pas encore analysees). Resultat : tableau + fichier CSV.
Les valeurs envoyees sont NORMALES (aucune alerte) : on charge Collection, pas Alert.
"""

import argparse
import csv
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

COLLECTION_URL = "http://localhost:8001"
ANALYSIS_URL = "http://localhost:8002"

# capteurs 1 a 9 : (unite, valeur normale) ; 1,4,7 temperature - 2,5,8 air - 3,6,9 sol
_TYPES = [("C", 22.0), ("%", 60.0), ("%", 50.0)]
SENSORS = {sid: _TYPES[(sid - 1) % 3] for sid in range(1, 10)}


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def percentile(sorted_values, p):
    if not sorted_values:
        return float("nan")
    k = min(len(sorted_values) - 1, int(round(p / 100 * (len(sorted_values) - 1))))
    return sorted_values[k]


def worker(endpoint, stop_at, results, worker_id):
    """Un client : envoie des requetes en boucle jusqu'a stop_at, mesure chaque latence."""
    latencies = []
    errors = 0
    sid = worker_id % 9 + 1
    with httpx.Client(base_url=COLLECTION_URL, timeout=10.0) as client:
        while time.monotonic() < stop_at:
            t0 = time.perf_counter()
            try:
                if endpoint == "post":
                    unit, value = SENSORS[sid]
                    body = {"sensor_id": sid, "value": value, "unit": unit, "timestamp": now_iso()}
                    ok = client.post("/measurements", json=body).status_code == 201
                else:
                    ok = client.get("/measurements/latest").status_code == 200
            except httpx.HTTPError:
                ok = False
            elapsed = time.perf_counter() - t0
            if ok:
                latencies.append(elapsed)
            else:
                errors += 1
            sid = sid % 9 + 1
    results.append((latencies, errors))


def lag_sampler(stop_event, samples):
    """Toutes les 2 s : retard d'Analysis = derniere mesure stockee - curseur d'Analysis."""
    with httpx.Client(timeout=5.0) as client:
        while not stop_event.is_set():
            try:
                last = client.get(f"{COLLECTION_URL}/measurements", params={"limit": 1}).json()[0]["id"]
                cursor = client.get(f"{ANALYSIS_URL}/status").json()["last_measurement_id"]
                samples.append(last - cursor)
            except (httpx.HTTPError, IndexError, KeyError, ValueError):
                pass
            stop_event.wait(2.0)


def run_level(endpoint, clients, duration):
    results = []
    lag = []
    stop_event = threading.Event()
    sampler = threading.Thread(target=lag_sampler, args=(stop_event, lag), daemon=True)
    stop_at = time.monotonic() + duration
    threads = [
        threading.Thread(target=worker, args=(endpoint, stop_at, results, i))
        for i in range(clients)
    ]
    sampler.start()
    t0 = time.monotonic()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.monotonic() - t0
    stop_event.set()
    sampler.join(timeout=5)

    latencies = sorted(x for lat, _ in results for x in lat)
    errors = sum(e for _, e in results)
    ok = len(latencies)
    total = ok + errors
    return {
        "clients": clients,
        "requetes": total,
        "erreurs": errors,
        "taux_erreur_pct": round(100 * errors / total, 2) if total else 0.0,
        "debit_req_s": round(ok / elapsed, 1),
        "p50_ms": round(percentile(latencies, 50) * 1000, 1),
        "p95_ms": round(percentile(latencies, 95) * 1000, 1),
        "p99_ms": round(percentile(latencies, 99) * 1000, 1),
        "max_ms": round(latencies[-1] * 1000, 1) if latencies else float("nan"),
        "retard_max": max(lag) if lag else "",
    }


def main():
    ap = argparse.ArgumentParser(description="Test de charge SmartAgri Monitor")
    ap.add_argument("--endpoint", choices=["post", "latest"], default="post")
    ap.add_argument("--levels", default="1,5,10,20,50", help="nombres de clients, separes par des virgules")
    ap.add_argument("--duration", type=int, default=30, help="duree d'un palier en secondes")
    ap.add_argument("--pause", type=int, default=10, help="pause entre deux paliers (Analysis rattrape son retard)")
    ap.add_argument("--out", default=None, help="fichier CSV de sortie")
    args = ap.parse_args()

    levels = [int(x) for x in args.levels.split(",")]
    out = Path(args.out or f"docs/resultats/charge-{args.endpoint}.csv")

    for name, url in [("Data Collection", COLLECTION_URL), ("Analysis", ANALYSIS_URL)]:
        try:
            httpx.get(f"{url}/health", timeout=3.0).raise_for_status()
        except httpx.HTTPError as e:
            sys.exit(f"{name} ne repond pas sur {url} ({e.__class__.__name__}). Lance : docker compose up -d")

    rows = []
    for i, n in enumerate(levels):
        print(f"-> {n} client(s) pendant {args.duration} s ({args.endpoint}) ...", flush=True)
        row = run_level(args.endpoint, n, args.duration)
        rows.append(row)
        print(f"   {row['debit_req_s']} req/s, p95 = {row['p95_ms']} ms, erreurs = {row['erreurs']}", flush=True)
        if i < len(levels) - 1:
            time.sleep(args.pause)

    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print()
    header = ["clients", "requetes", "erreurs", "debit_req_s", "p50_ms", "p95_ms", "p99_ms", "max_ms", "retard_max"]
    print("  ".join(f"{h:>11}" for h in header))
    for r in rows:
        print("  ".join(f"{str(r[h]):>11}" for h in header))
    print(f"\nResultat sauvegarde : {out}")


if __name__ == "__main__":
    main()