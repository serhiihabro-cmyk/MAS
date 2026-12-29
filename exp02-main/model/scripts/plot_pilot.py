"""Optional figures for the completed EXP-01 pilot (requires Matplotlib)."""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("results", type=Path)
args = p.parse_args()
folder = args.results

def read(name):
    with (folder / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))

raw = read("screening_summary.csv")
rows = [r for r in raw if float(r["social_scale"]) == 1]
sides = sorted({int(r["side"]) for r in rows})
supplies = sorted({int(r["supply"]) for r in rows})
by = {(int(r["side"]), int(r["supply"])): r for r in rows}
fig, axs = plt.subplots(1, 2, figsize=(10.6, 4.6), layout="constrained")
fig.suptitle("EXP-01: калібрування середовища за базових соціальних ваг", fontsize=13)
for i, (key, title, cm, limits) in enumerate([
    ("resource_fraction_median", "Зібрані ресурси, %", "YlGnBu", (25, 100)),
    ("cumulative_isolation_median", "Час без видимих сусідів, %¹", "YlOrRd", (0, 45)),
]):
    ax = axs[i]
    matrix = np.array([[100 * float(by[s, r][key]) for r in supplies] for s in sides])
    image = ax.imshow(matrix, cmap=cm, vmin=limits[0], vmax=limits[1])
    ax.set_xticks(range(len(supplies)), supplies)
    ax.set_yticks(range(len(sides)), [f"{s}×{s}" for s in sides])
    ax.set_title(title)
    ax.set_xlabel("Початковий запас ресурсів")
    if i == 0:
        ax.set_ylabel("Розмір середовища")
    for y, s in enumerate(sides):
        for x, r in enumerate(supplies):
            value = matrix[y, x]
            color = "white" if (value-limits[0])/(limits[1]-limits[0]) > .66 else "#18212a"
            ax.text(x, y, f"{value:.1f}".replace(".", ","), ha="center", va="center", color=color)
            if (s, r) == (200, 500):
                ax.add_patch(plt.Rectangle((x-.47, y-.47), .94, .94, fill=False, edgecolor="#a236aa", lw=2))
    fig.colorbar(image, ax=ax, shrink=.75)
fig.supxlabel("Медіани за 6 seed-ами.  ¹ Частка активних агентів-кроків.", fontsize=10)
fig.savefig(folder / "pilot_screening.png", dpi=160)
