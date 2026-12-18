"""
build_vix_side.py  (Volatility workstream, Task V4)

Turns the long futures table into one row per trading day, and joins it with
the four volatility indexes. This is the Volatility side's hand-off file.

Reads:   data/futures_long.parquet     (made by build_futures.py)
         data/raw/vol_indexes.csv      (made by download_cboe.py)
Saves:   data/vix_side.parquet

Columns in the output (one row per trading day):
    vix, vix9d, vix3m, vvix   the four volatility indexes (close)
    c1, f1, t1                front contract: name, settle price, trading days left
    c2, f2, t2                second contract: the same
    f30                       blend of f1 and f2 with about one month (21 trading days) left

Run it from the repo root (the vol-weather folder):
    python3 src/build_vix_side.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

FUTURES_FILE = Path("data/futures_long.parquet")
INDEX_FILE = Path("data/raw/vol_indexes.csv")
OUT_FILE = Path("data/vix_side.parquet")
TARGET_DAYS = 21   # about one calendar month of trading days


def main() -> None:
    fut = pd.read_parquet(FUTURES_FILE)
    idx = pd.read_csv(INDEX_FILE, parse_dates=["date"]).set_index("date")

    # 1. Trading days left until expiry (weekends skipped; holidays ignored).
    fut["days_left"] = np.busday_count(
        fut["date"].values.astype("datetime64[D]"),
        fut["expiry"].values.astype("datetime64[D]"),
    )

    # 2. Keep contracts that have not expired yet, nearest first.
    #    On its expiry day a contract has 0 days left and is skipped,
    #    so the next contract becomes the front one.
    live = fut[fut["days_left"] > 0].sort_values(["date", "days_left"])
    rank = live.groupby("date").cumcount()          # 0 = front, 1 = second

    front = (live[rank == 0].set_index("date")
             [["contract", "settle", "days_left"]]
             .rename(columns={"contract": "c1", "settle": "f1", "days_left": "t1"}))
    second = (live[rank == 1].set_index("date")
              [["contract", "settle", "days_left"]]
              .rename(columns={"contract": "c2", "settle": "f2", "days_left": "t2"}))
    daily = front.join(second, how="left")

    # 3. f30: blend f1 and f2 so the result always has about 21 trading days left.
    #    w is the weight on f1, kept between 0 and 1.
    w = ((daily["t2"] - TARGET_DAYS) / (daily["t2"] - daily["t1"])).clip(0, 1)
    daily["f30"] = w * daily["f1"] + (1 - w) * daily["f2"]

    # 4. Join with the indexes. Keep only days that have futures prices.
    out = idx.join(daily, how="inner")
    out.index.name = "date"
    out = out[["vix", "vix9d", "vix3m", "vvix", "c1", "f1", "t1", "c2", "f2", "t2", "f30"]]

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT_FILE)

    # ---------------- Checks ----------------
    print(f"Days:          {len(out):,}")
    print(f"From - to:     {out.index.min().date()} to {out.index.max().date()}")
    print(f"Duplicate days: {out.index.duplicated().sum()}  (should be 0)")
    print(f"Days with no second contract (f30 blank): {out['f2'].isna().sum()}"
          "  (only in the thin early years is this normal)")
    print(f"t1 ranges from {out['t1'].min()} to {out['t1'].max()} trading days")

    both = out.dropna(subset=["f1", "f2", "f30"])
    between = ((both["f30"] >= both[["f1", "f2"]].min(axis=1) - 1e-9) &
               (both["f30"] <= both[["f1", "f2"]].max(axis=1) + 1e-9)).mean()
    print(f"f30 lies between f1 and f2 on {between:.0%} of days  (should be 100%)")

    has_vix = both.dropna(subset=["vix"])
    contango = (has_vix["f30"] > has_vix["vix"]).mean()
    print(f"Contango (f30 above VIX) on {contango:.0%} of days  (expect roughly 75-85%)")

    print("\nSanity check around Volmageddon and the COVID crash:")
    cols = ["vix", "c1", "f1", "t1", "f2", "f30"]
    for start, end in [("2018-02-01", "2018-02-07"), ("2020-03-12", "2020-03-18")]:
        print(out.loc[start:end, cols].round(2).to_string())
        print()

    print(f"Saved {OUT_FILE}")


if __name__ == "__main__":
    main()
