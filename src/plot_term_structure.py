"""
plot_term_structure.py  (Week 1, first chart)

Plots the VIX against the one-month futures price (f30) from 2004 to today,
and below it the gap between them:
    gap = f30 - VIX
    above 0  -> contango      (calm: futures above the VIX, short sellers collect the slide)
    below 0  -> backwardation (panic: futures below the VIX, short sellers lose)
The big VIX spikes are marked on both panels.

Reads:   data/master.parquet
Saves:   figures/01_vix_vs_f30.png

Run it from the repo root (the vol-weather folder):
    python3 src/plot_term_structure.py
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")                      # draw to a file, no window needed
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

IN_FILE = Path("data/master.parquet")
OUT_FILE = Path("figures/01_vix_vs_f30.png")

# Colors (validated default palette): two series, plus a blue/red diverging pair.
VIX_COLOR = "#257de0"        # blue
F30_COLOR = "#f47230"        # orange
CONTANGO_COLOR = "#257de0"   # blue  = calm
BACKWARD_COLOR = "#ec4647"   # red   = panic
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"

# Big VIX spikes to mark: label and the month to search for the peak close.
EVENTS = [
    ("2008 crisis", "2008-10"),
    ("Flash crash", "2010-05"),
    ("US downgrade", "2011-08"),
    ("China selloff", "2015-08"),
    ("Volmageddon", "2018-02"),
    ("COVID", "2020-03"),
    ("Yen unwind", "2024-08"),
    ("Tariff shock", "2025-04"),
    ("Mar 2026", "2026-03"),
]


def main() -> None:
    m = pd.read_parquet(IN_FILE)
    m = m.loc["2004-03-26":].dropna(subset=["vix", "f30"])
    gap = m["f30"] - m["vix"]

    plt.rcParams.update({"font.family": "sans-serif", "font.size": 10,
                         "text.color": TEXT, "axes.labelcolor": TEXT_2,
                         "xtick.color": TEXT_2, "ytick.color": TEXT_2})
    fig, (top, bottom) = plt.subplots(
        2, 1, figsize=(13, 7.5), sharex=True,
        gridspec_kw={"height_ratios": [2.2, 1], "hspace": 0.08})

    # Top panel: VIX and f30
    top.plot(m.index, m["vix"], color=VIX_COLOR, lw=1.1, label="VIX (spot fear level)")
    top.plot(m.index, m["f30"], color=F30_COLOR, lw=1.1, label="f30 (one-month VIX future)")
    top.set_ylabel("VIX points")
    top.set_ylim(0, max(m["vix"].max(), m["f30"].max()) * 1.4)   # headroom for labels
    # Legend sits above the plot, next to the subtitle, so it never covers labels.
    fig.legend(loc="upper right", bbox_to_anchor=(0.98, 0.935), frameon=False, ncol=2)

    # Bottom panel: the gap, blue when calm, red when panicking
    bottom.fill_between(gap.index, gap, 0, where=gap >= 0, color=CONTANGO_COLOR,
                        alpha=0.55, lw=0, interpolate=True)
    bottom.fill_between(gap.index, gap, 0, where=gap < 0, color=BACKWARD_COLOR,
                        alpha=0.85, lw=0, interpolate=True)
    bottom.axhline(0, color=TEXT_2, lw=0.8)
    bottom.set_ylabel("f30 − VIX (points)")
    share = (gap > 0).mean()
    bottom.text(0.005, 0.93, f"Contango (calm): {share:.0%} of days",
                transform=bottom.transAxes, color=TEXT_2, va="top", fontsize=9)
    bottom.text(0.005, 0.06, "Backwardation (panic)", transform=bottom.transAxes,
                color=TEXT_2, va="bottom", fontsize=9)

    # Mark the big spikes on both panels, labels staggered so they don't collide
    y_top = top.get_ylim()[1]
    for i, (label, month) in enumerate(EVENTS):
        window = m.loc[month:month, "vix"]       # every day in that month
        if window.empty:                          # month not in the data
            continue
        day = window.idxmax()
        for ax in (top, bottom):
            ax.axvline(day, color="#9c9c9c", lw=0.7, ls=(0, (3, 3)), zorder=0)
        y = y_top * [0.97, 0.89, 0.81][i % 3]      # three label heights so neighbors don't collide
        # Labels near the right edge go on the left of their line, so they aren't cut off.
        near_end = (m.index.max() - day).days < 365
        text = f"{label} \nVIX {window.max():.0f} " if near_end else f" {label}\n VIX {window.max():.0f}"
        top.text(day, y, text, fontsize=8.5, color=TEXT, va="top",
                 ha="right" if near_end else "left")

    for ax in (top, bottom):
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.spines["left"].set_color(GRID)
        ax.spines["bottom"].set_color(GRID)
    bottom.xaxis.set_major_locator(mdates.YearLocator(2))
    bottom.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    bottom.set_xlim(m.index.min(), m.index.max())

    fig.suptitle("The VIX futures curve flips from calm to panic in days",
                 x=0.07, ha="left", fontsize=14, fontweight="bold", y=0.97)
    fig.text(0.07, 0.915, f"Daily, {m.index.min():%b %Y} to {m.index.max():%b %Y}. "
             "Source: Cboe (VIX index, VIX futures settlements).",
             fontsize=9, color=TEXT_2)
    fig.subplots_adjust(left=0.08, right=0.98, top=0.88, bottom=0.07)

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_FILE, dpi=150)
    print(f"Contango on {share:.0%} of days; deepest backwardation "
          f"{gap.min():.1f} points on {gap.idxmin().date()}")
    print(f"Saved {OUT_FILE}")


if __name__ == "__main__":
    main()
