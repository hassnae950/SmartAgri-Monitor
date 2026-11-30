"""
Genere les graphes du test de charge a partir des CSV produits par loadtest.py.

Entrees  (docs/resultats/) : charge-post.csv  (obligatoire)
                              charge-latest.csv (optionnel)
Sorties  (docs/resultats/graphes/) :
    1_debit_vs_clients.png    debit (req/s) selon le nombre de clients
    2_latence_vs_clients.png  latences p50 / p95 / p99 selon le nombre de clients
    3_retard_analysis.png     retard d'Analysis (mesures) en ecriture + modele debit x intervalle

Usage (depuis la racine du projet) :
    python tests\\load\\plot_results.py
    python tests\\load\\plot_results.py --interval 5
"""

import argparse
import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # pas de fenetre : on ecrit directement des fichiers PNG
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "docs" / "resultats"
OUT = RESULTS / "graphes"

COLOR_POST = "#1f6f8b"
COLOR_LATEST = "#d1603d"
COLORS_P = {"p50_ms": "#2a9d8f", "p95_ms": "#e9c46a", "p99_ms": "#e76f51"}


def read_csv(path):
    """Lit un CSV de loadtest.py et retourne une liste de dicts avec des nombres."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [{k: float(v) for k, v in row.items()} for row in rows]


def style(ax, title, xlabel, ylabel):
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(True, alpha=0.3)
    ax.spines[["top", "right"]].set_visible(False)


def set_client_ticks(ax, clients):
    """Axe X categoriel : les paliers (1, 5, 10, 20, 50) sont equidistants."""
    ax.set_xticks(range(len(clients)))
    ax.set_xticklabels([str(int(c)) for c in clients])


def graph_debit(post, latest):
    fig, ax = plt.subplots(figsize=(7, 4.2))
    clients = [r["clients"] for r in post]
    x = range(len(clients))
    ax.plot(x, [r["debit_req_s"] for r in post], "o-", color=COLOR_POST,
            lw=2, label="Ecriture : POST /measurements")
    if latest:
        # les paliers sont les memes ; on suppose le meme ordre
        ax.plot(range(len(latest)), [r["debit_req_s"] for r in latest], "s-",
                color=COLOR_LATEST, lw=2, label="Lecture : GET /measurements/latest")
    set_client_ticks(ax, clients)
    ax.set_ylim(bottom=0)
    style(ax, "Debit selon le nombre de clients simultanes",
          "Clients simultanes", "Debit (requetes / seconde)")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "1_debit_vs_clients.png", dpi=150)
    plt.close(fig)


def graph_latence(post, latest):
    datasets = [("Ecriture : POST /measurements", post)]
    if latest:
        datasets.append(("Lecture : GET /measurements/latest", latest))

    fig, axes = plt.subplots(1, len(datasets), figsize=(6.2 * len(datasets), 4.2),
                             sharey=True, squeeze=False)
    # echelle verticale commune = plus grande p99 de tous les jeux de donnees
    ymax = max(r["p99_ms"] for _, rows in datasets for r in rows) * 1.1
    for ax, (title, rows) in zip(axes[0], datasets):
        clients = [r["clients"] for r in rows]
        for key, label in (("p50_ms", "p50"), ("p95_ms", "p95"), ("p99_ms", "p99")):
            ax.plot(range(len(rows)), [r[key] for r in rows], "o-",
                    color=COLORS_P[key], lw=2, label=label)
        set_client_ticks(ax, clients)
        ax.set_ylim(0, ymax)
        style(ax, title, "Clients simultanes", "Latence (ms)")
        ax.legend(frameon=False, title="Percentile")
    fig.suptitle("Latence selon le nombre de clients (meme echelle verticale)",
                 fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT / "2_latence_vs_clients.png", dpi=150)
    plt.close(fig)


def graph_retard(post, interval):
    fig, ax = plt.subplots(figsize=(7, 4.2))
    clients = [r["clients"] for r in post]
    x = list(range(len(clients)))
    observed = [r["retard_max"] for r in post]
    model = [r["debit_req_s"] * interval for r in post]

    ax.plot(x, observed, "o-", color=COLOR_POST, lw=2, label="Retard max mesure")
    ax.plot(x, model, "s--", color="#888888", lw=1.5,
            label=f"Modele : debit x {interval:g} s (intervalle d'analyse)")
    for xi, v in zip(x, observed):
        ax.annotate(f"{v:.0f}", (xi, v), textcoords="offset points",
                    xytext=(0, 8), ha="center", fontsize=9)
    set_client_ticks(ax, clients)
    ax.set_ylim(0, max(observed + model) * 1.2)
    style(ax, "Retard d'Analysis pendant l'ecriture (mesures non encore analysees)",
          "Clients simultanes", "Retard max (nb de mesures)")
    ax.legend(frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(OUT / "3_retard_analysis.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="Graphes du test de charge")
    parser.add_argument("--interval", type=float, default=5.0,
                        help="ANALYSIS_INTERVAL_SECONDS utilise pendant le test (defaut 5)")
    args = parser.parse_args()

    post_file = RESULTS / "charge-post.csv"
    latest_file = RESULTS / "charge-latest.csv"
    if not post_file.exists():
        sys.exit(f"Fichier introuvable : {post_file}")

    post = read_csv(post_file)
    latest = read_csv(latest_file) if latest_file.exists() else None
    if latest is None:
        print(f"[info] {latest_file.name} absent : graphes en ecriture seulement")

    OUT.mkdir(parents=True, exist_ok=True)
    graph_debit(post, latest)
    graph_latence(post, latest)
    graph_retard(post, args.interval)
    print(f"Graphes ecrits dans : {OUT}")
    for p in sorted(OUT.glob("*.png")):
        print("  -", p.name)


if __name__ == "__main__":
    main()
