"""
build_futures.py  (Volatility workstream, Task V3)

Stacks every downloaded VIX futures file into one clean table,
with one row per contract per trading day.

Reads:   data/raw/futures/VX_YYYY_MM.csv     (made by download_futures.py)
Saves:   data/futures_long.parquet

Columns in the output:
    date            trading day
    contract        contract month, e.g. "2018-02"
    settle          official end-of-day price (we always use Settle, never Close)
    volume          contracts traded that day
    open_interest   contracts still open at the end of the day
    expiry          the contract's final settlement (expiry) date

Run it from the repo root (the vol-weather folder):
    python3 src/build_futures.py
"""

import csv
import re
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

IN_DIR = Path("data/raw/futures")
OUT_FILE = Path("data/futures_long.parquet")
NAME_PATTERN = re.compile(r"VX_(\d{4})_(\d{2})\.csv$")
RESCALE_DATE = pd.Timestamp("2007-03-26")   # VIX futures rescaled from 10 x VIX to 1 x VIX


def third_friday(year: int, month: int) -> date:
    d = date(year, month, 15)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def standard_expiry(year: int, month: int) -> date:
    """Wednesday 30 days before the third Friday of the following month."""
    ny, nm = (year + 1, 1) if month == 12 else (year, month + 1)
    return third_friday(ny, nm) - timedelta(days=30)


ODD_LINES = []   # lines with extra, non-empty values, reported at the end


def read_rows(path: Path) -> pd.DataFrame:
    """Read a Cboe CSV forgivingly.

    Some older files have an extra comma at the end of some lines, which makes
    pandas stop with "Expected 11 fields, saw 12". Here every line is cut to the
    header's length. If a cut-off value is not empty, the line is remembered so
    we can look at it, because that could mean real data is being dropped.
    """
    with open(path, newline="") as fh:
        rows = list(csv.reader(fh))
    header = [c.strip() for c in rows[0]]
    n = len(header)
    body = []
    for line_no, row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in row):
            continue                                  # skip blank lines
        extra = [c for c in row[n:] if c.strip()]
        if extra:
            ODD_LINES.append((path.name, line_no, ",".join(row)))
        body.append(row[:n] + [""] * (n - len(row)))
    return pd.DataFrame(body, columns=header)


def read_one(path: Path) -> pd.DataFrame:
    """Read one contract file and keep the columns we need."""
    year, month = map(int, NAME_PATTERN.search(path.name).groups())
    df = read_rows(path)

    out = pd.DataFrame({
        "date": pd.to_datetime(df["Trade Date"]),
        "contract": f"{year}-{month:02d}",
        "settle": pd.to_numeric(df["Settle"], errors="coerce"),
        "volume": pd.to_numeric(df.get("Total Volume"), errors="coerce"),
        "open_interest": pd.to_numeric(df.get("Open Interest"), errors="coerce"),
    })

    # Step 2: drop days before the contract really traded (Settle is 0 or blank).
    out = out[out["settle"] > 0].sort_values("date")

    # Step 2b: before 26 March 2007, VIX futures were quoted at 10 x the VIX
    # (the "VBI" index, $100 multiplier). Cboe then divided prices by 10 and raised
    # the multiplier to $1,000, so the dollar value did not change. Put the old
    # prices on today's scale.
    out.loc[out["date"] < RESCALE_DATE, "settle"] /= 10

    # Step 3: the expiry date.
    # For an expired contract, the last row in its file is the final settlement day.
    # For a contract still trading, the last row is just "yesterday", so we use
    # the calculated date instead.
    calculated = pd.Timestamp(standard_expiry(year, month))
    last_day = out["date"].max()
    if pd.notna(last_day) and last_day >= calculated - pd.Timedelta(days=3):
        out["expiry"] = last_day           # expired: trust the file
    else:
        out["expiry"] = calculated         # still trading: use the rule
    return out


def main() -> None:
    files = sorted(IN_DIR.glob("VX_*.csv"))
    if not files:
        raise SystemExit(f"No files found in {IN_DIR}. Run download_futures.py first.")

    # Step 1: stack every file into one table.
    parts = [read_one(p) for p in files]
    fut = pd.concat(parts, ignore_index=True)
    fut = fut.drop_duplicates(["date", "contract"]).sort_values(["date", "expiry"])
    fut = fut.reset_index(drop=True)

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    fut.to_parquet(OUT_FILE, index=False)

    # Checks
    print(f"Files read:        {len(files)}")
    print(f"Rows kept:         {len(fut):,}")
    print(f"Contracts:         {fut['contract'].nunique()}")
    print(f"Dates:             {fut['date'].min().date()} to {fut['date'].max().date()}")

    per_day = fut.groupby("date")["contract"].nunique()
    print(f"Contracts per day: usually {int(per_day.median())} (min {per_day.min()}, max {per_day.max()})")

    expiries = fut.drop_duplicates("contract")["expiry"]
    weekdays = expiries.dt.day_name().value_counts()
    print("\nExpiry weekdays (should be almost all Wednesday):")
    for day, n in weekdays.items():
        print(f"  {day}: {n}")

    print("\nSanity check: the three nearest contracts on 5 Feb 2018 (Volmageddon).")
    print("The front contract should be far above its level a week earlier.")
    for day in ["2018-01-29", "2018-02-05"]:
        print(f"\n  {day}:")
        print(fut[fut["date"] == day].head(3).to_string(index=False))

    print("\nRescale check around 26 Mar 2007 (front contract should NOT jump 10x):")
    around = fut[(fut["date"] >= "2007-03-21") & (fut["date"] <= "2007-03-28")]
    print(around.groupby("date").first()[["contract", "settle"]].to_string())

    if ODD_LINES:
        print(f"\n{len(ODD_LINES)} lines had extra non-empty values (first 5 shown):")
        for name, line_no, text in ODD_LINES[:5]:
            print(f"  {name} line {line_no}: {text}")
    else:
        print("\nNo lines had extra non-empty values (extra commas, if any, were empty).")

    print(f"\nSaved {OUT_FILE}")


if __name__ == "__main__":
    main()
