"""One picture for the README: what choosing by reach gains over choosing the busiest markets."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

INK, QUIET, CHILLI, STONE, PAPER = "#2b2620", "#6d665c", "#b5301c", "#a39a8b", "#fbf8f1"


def draw(found: dict, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    nets = found["networks"]
    n = range(1, len(nets) + 1)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK, "axes.labelcolor": QUIET, "xtick.color": QUIET, "ytick.color": QUIET})
    fig, ax = plt.subplots(figsize=(9, 4.8), facecolor=PAPER)
    ax.set_facecolor(PAPER)
    for key, colour, name in (("both", CHILLI, "Chosen by reach"), ("busiest", STONE, "Busiest markets")):
        y = [100 * k[key] for k in nets]
        ax.plot(n, y, color=colour, lw=2, marker="o", ms=8, markeredgecolor=PAPER, markeredgewidth=2, clip_on=False)
        ax.annotate(name, (len(nets), y[-1]), xytext=(12, 0), textcoords="offset points", va="center", fontweight="bold")
        for i in (0, len(nets) - 1):
            ax.annotate(f"{y[i]:.0f}%", (i + 1, y[i]), xytext=(0, 11), textcoords="offset points", ha="center")
    ax.set(xlim=(0.8, len(nets) + 0.1), ylim=(0, 100), xticks=list(n), xlabel="Number of kitchens", yticks=range(0, 101, 25))
    ax.set_yticklabels([f"{v}%" for v in range(0, 101, 25)])
    ax.grid(axis="y", color="#e4ddd0", lw=1)
    ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    fig.suptitle("Share of Gurugram that gets its food hot", x=0.07, y=0.97, ha="left", fontsize=14, fontweight="bold")
    fig.text(0.07, 0.885, "70% home space, 30% office places. Riding times and cooling are assumptions, set in config.yml.", color=QUIET, fontsize=10)
    fig.subplots_adjust(left=0.07, right=0.8, top=0.83, bottom=0.13)
    fig.savefig(folder / "kitchens.png", dpi=150)
    plt.close(fig)
