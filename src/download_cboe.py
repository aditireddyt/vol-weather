"""
download_cboe.py  (Volatility workstream, Task V1)

Downloads the full daily history of four Cboe volatility indexes:
    VIX    expected S&P 500 volatility over the next 30 days
    VIX9D  same, next 9 days
    VIX3M  same, next 3 months
    VVIX   expected volatility of the VIX itself

What it saves (all inside data/raw/, which Git ignores):
    VIX.csv, VIX9D.csv, VIX3M.csv, VVIX.csv   untouched downloads
    vol_indexes.csv                           one table: date + four closing values

Run it from the repo root (the vol-weather folder):
    python3 src/download_cboe.py
"""

import io
from pathlib import Path

import pandas as pd
import requests

BASE_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/"
INDEXES = ["VIX", "VIX9D", "VIX3M", "VVIX"]
RAW_DIR = Path("data/raw")


def download_index(name: str) -> pd.DataFrame:
    """Download one index's history CSV from Cboe and save the raw file."""
    url = f"{BASE_URL}{name}_History.csv"
    # A browser-like User-Agent avoids occasional refusals of plain scripts.
    resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    resp.raise_for_status()
    df = pd.read_csv(io.StringIO(resp.text))
    df.to_csv(RAW_DIR / f"{name}.csv", index=False)
    return df


def to_close_series(df: pd.DataFrame, name: str) -> pd.Series:
    """Keep only the date and the closing value, whatever the file's columns are.

    Most Cboe files have DATE, OPEN, HIGH, LOW, CLOSE. Some (like VVIX) have
    just DATE and one value column. This handles both.
    """
    cols = {c.strip().upper(): c for c in df.columns}
    date_col = cols.get("DATE", df.columns[0])

    if "CLOSE" in cols:
        value_col = cols["CLOSE"]
    elif name.upper() in cols:
        value_col = cols[name.upper()]
    else:
        value_col = df.columns[-1]

    s = pd.Series(
        pd.to_numeric(df[value_col], errors="coerce").values,
        index=pd.to_datetime(df[date_col]),
        name=name.lower(),
    )
    s.index.name = "date"
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s.dropna()


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    series = []
    for name in INDEXES:
        print(f"Downloading {name} ...")
        raw = download_index(name)
        s = to_close_series(raw, name)
        print(f"  columns in file: {list(raw.columns)}")
        print(f"  {len(s):,} days, from {s.index.min().date()} to {s.index.max().date()}")
        series.append(s)

    # Outer join keeps each index's full history; later indexes are blank early on.
    combined = pd.concat(series, axis=1)
    combined.to_csv(RAW_DIR / "vol_indexes.csv")
    print(f"\nSaved {RAW_DIR / 'vol_indexes.csv'}  ({len(combined):,} rows)")

    # Sanity check on two famous days.
    print("\nSanity check (VIX should be about 37 and about 83):")
    for day in ["2018-02-05", "2020-03-16"]:
        ts = pd.Timestamp(day)
        if ts in combined.index:
            print(f"  {day}: VIX = {combined.loc[ts, 'vix']:.2f}")
        else:
            print(f"  {day}: not found, check the dates")


if __name__ == "__main__":
    main()
