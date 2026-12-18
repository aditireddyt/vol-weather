"""
clean.py  (both workstreams, end of Week 1)

Joins the two hand-off files into one master table and adds the main
VIX-based spike target.

Reads:   data/vix_side.parquet   (Volatility side: VIX indexes, f1/f2/t1/t2/f30)
         data/spy_side.parquet   (Market side: SPY/SVXY/VIXY prices, returns, realized vol)
Saves:   data/master.parquet     (one row per trading day, every date from both sides)

Main spike target (the answer key for the spike-probability model):
    spike = 1 if, within the next 22 trading days, the VIX's highest close is
            at least SPIKE_RATIO x today's VIX AND at least SPIKE_FLOOR.
    spike = 0 otherwise.
    spike is blank for the last 22 days (the future is not known yet).
It uses future data on purpose. It must NEVER be used as an input to a model.

Run it from the repo root (the vol-weather folder):
    python3 src/clean.py
"""

from pathlib import Path

import pandas as pd

VIX_FILE = Path("data/vix_side.parquet")
SPY_FILE = Path("data/spy_side.parquet")
OUT_FILE = Path("data/master.parquet")

HORIZON = 22          # trading days, about one month
SPIKE_RATIO = 1.5     # at least a 50% jump ...
SPIKE_FLOOR = 25      # ... and the peak must reach at least 25

# Big VIX peaks in the design period (2010-2019), used to check which
# spike settings catch real danger. Date = day of the peak close.
DESIGN_EVENTS = {
    "May 2010 flash crash": "2010-05-20",
    "Aug 2011 US downgrade": "2011-08-08",
    "Aug 2015 China selloff": "2015-08-24",
    "Feb 2018 Volmageddon": "2018-02-05",
    "Dec 2018 selloff": "2018-12-24",
}


def future_max(series: pd.Series, horizon: int) -> pd.Series:
    """Highest value over the next `horizon` rows, not counting today.
    Blank if any of those future values is missing (e.g. the last rows)."""
    ahead = pd.concat([series.shift(-k) for k in range(1, horizon + 1)], axis=1)
    return ahead.max(axis=1, skipna=False)


def spike_flag(vix: pd.Series, peak: pd.Series, ratio: float, floor: float) -> pd.Series:
    flag = ((peak >= ratio * vix) & (peak >= floor)).astype(float)
    return flag.where(peak.notna() & vix.notna())


def main() -> None:
    vix_side = pd.read_parquet(VIX_FILE)
    spy_side = pd.read_parquet(SPY_FILE)
    for name, df in [("vix_side", vix_side), ("spy_side", spy_side)]:
        assert df.index.name == "date", f"{name}: index must be named 'date', found {df.index.name!r}"

    # 1. Join, keeping every date from both sides (blanks where a series has not started).
    master = vix_side.join(spy_side, how="outer").sort_index()

    # Drop a half-finished last day (e.g. today's row before every price is final).
    last_full = master[["vix", "spy_price"]].dropna().index.max()
    trimmed = master.index[master.index > last_full]
    master = master.loc[:last_full]

    # 2. Main spike target from the VIX.
    vix = master["vix"]
    peak = future_max(vix, HORIZON)
    master["vix_peak_next"] = peak
    master["spike"] = spike_flag(vix, peak, SPIKE_RATIO, SPIKE_FLOOR)

    # 3. Settings check on the design period only (2010-2019).
    design = master.loc["2010":"2019"]
    print("Spike settings on 2010-2019 only (share of days with spike = 1,")
    print("and how many of the 5 big VIX peaks were flagged in the 22 days before):\n")
    print("            floor 20        floor 25        floor 30")
    for ratio in [1.4, 1.5, 1.6]:
        cells = []
        for floor in [20, 25, 30]:
            flag = spike_flag(design["vix"], design["vix_peak_next"], ratio, floor)
            caught = 0
            for day in DESIGN_EVENTS.values():
                before = flag.loc[:day].iloc[-HORIZON - 1:-1]
                caught += int((before == 1).any())
            cells.append(f"{flag.mean():.3f}  {caught}/5")
        print(f"  {int(round((ratio - 1) * 100))}% jump   " + "    ".join(cells))
    print(f"\nUsing {int(round((SPIKE_RATIO - 1) * 100))}% jump and floor {SPIKE_FLOOR}.\n")

    # 4. Checks.
    print(f"Days: {len(master):,} | from {master.index.min().date()} to {master.index.max().date()}")
    if len(trimmed):
        print(f"Trimmed {len(trimmed)} unfinished day(s) at the end: "
              f"{', '.join(str(d.date()) for d in trimmed)}")
    print(f"Duplicate days: {master.index.duplicated().sum()}  (should be 0)")
    print("\nFirst date with data:")
    for col in ["vix", "vvix", "vix3m", "vix9d", "f1", "spy_price", "svxy_price"]:
        print(f"  {col:11s} {master[col].first_valid_index().date()}")
    print(f"\nSpike share of days (all years): {master['spike'].mean():.3f}")
    print(f"Last {HORIZON} days blank: {master['spike'].tail(HORIZON).isna().all()}")
    print("\nSpike around Volmageddon (should be 1 in the days before 5 Feb 2018):")
    print(master.loc["2018-01-26":"2018-02-06", ["vix", "vix_peak_next", "spike"]].round(2).to_string())

    master.to_parquet(OUT_FILE)
    print(f"\nSaved {OUT_FILE}  ({len(master.columns)} columns)")


if __name__ == "__main__":
    main()
