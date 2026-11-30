"""Graphes AVANT / APRES du test de charge (comparaison de deux series de mesures).

Entrees (docs/resultats/) : charge-latest-avant.csv, charge-latest-apres.csv,
                            charge-post.csv, charge-post-apres-index.csv
Sorties (docs/resultats/graphes/) : 4_latest_avant_apres.png, 5_post_avant_apres_index.png

Usage (depuis la racine du projet) :  python tests\\load\\plot_comparison.py
"""

import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RESULTS = Path(__file__).resolve().parents[2] / "docs" / "resultats"
OUT = RESULTS / "graphes"
GREY, BLUE = "#888888", "#1f6f8b"


def read_csv(name):
    path = RESULTS / name
    if not path.exists():
        sys.exit(f"Fichier introuvable : {path}")
    with open(path, newline="", encoding="utf-8") as f:
        return [{k: float(v) if v != "" else float("nan") for k, v in row.items()}
                for row in csv.DictReader(f)]


def compare(before, after, title, label_before, label_after, filename):
    if [r["clients"] for r in before] != [r["clients"] for r in after]:
        sys.exit("Les paliers (nombres de clients) different entre les deux series")
    x = list(range(len(before)))
    ticks = [str(int(r["clients"])) for r in before]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    panels = ((axes[0], "debit_req_s", "Debit (requetes / seconde)", "Debit"),
              (axes[1], "p95_ms", "Latence p95 (ms)", "Latence p95"))
    for ax, key, ylabel, name in panels:
        ax.plot(x, [r[key] for r in before], "o--", color=GREY, lw=2, label=label_before)
        ax.plot(x, [r[key] for r in after], "o-", color=BLUE, lw=2, label=label_after)
        ax.set_xticks(x)
        ax.set_xticklabels(ticks)
        ax.set_ylim(bottom=0)
        ax.set_title(name, fontsize=11, fontweight="bold")
        ax.set_xlabel("Clients simultanes")
        ax.set_ylabel(ylabel)
        ax.grid(True, alpha=0.3)
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(frameon=False)
    fig.suptitle(title, fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT / filename, dpi=150)
    plt.close(fig)
    print("  -", filename)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"Graphes ecrits dans : {OUT}")
    compare(read_csv("charge-latest-avant.csv"), read_csv("charge-latest-apres.csv"),
            "GET /measurements/latest : avant / apres optimisation de la requete",
            "Avant (tri de toute la table)", "Apres (1 lecture par capteur)",
            "4_latest_avant_apres.png")
    compare(read_csv("charge-post.csv"), read_csv("charge-post-apres-index.csv"),
            "POST /measurements : avant / apres ajout de l'index",
            "Avant l'index", "Apres l'index", "5_post_avant_apres_index.png")


if __name__ == "__main__":
    main()