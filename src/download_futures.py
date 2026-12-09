"""
download_futures.py  (Volatility workstream, Task V2)

Downloads the daily price file of every monthly VIX futures contract,
from the first contracts in 2004 up to the ones trading today.

Cboe keeps the files in two places with different link patterns:
    Contracts up to 2013 (archive), named by month code and year:
        .../archive/volume-and-price/CFE_F13_VX.csv        (F = Jan, 13 = 2013)
    Contracts from 2014 on, named by their expiry (settlement) date:
        .../historical_data/VX/VX_2025-01-22.csv

What it saves (inside data/raw/, which Git ignores):
    data/raw/futures/VX_YYYY_MM.csv     one untouched file per contract month
    data/raw/futures_manifest.csv       which links worked, and each file's size

Run it from the repo root (the vol-weather folder):
    python3 src/download_futures.py

It is safe to run again: contracts that have already expired and were
downloaded before are skipped; contracts still trading are refreshed.
"""

import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

OLD_URL = ("https://cdn.cboe.com/resources/futures/archive/volume-and-price/"
           "CFE_{code}{yy}_VX.csv")
NEW_URL = ("https://cdn.cboe.com/data/us/futures/market_statistics/"
           "historical_data/VX/VX_{day}.csv")

MONTH_CODES = "FGHJKMNQUVXZ"   # Jan..Dec, the standard futures month codes
FIRST_YEAR = 2004              # VIX futures started trading in 2004
LAST_ARCHIVE_YEAR = 2013       # contracts up to this year are in the archive
OUT_DIR = Path("data/raw/futures")
MANIFEST = Path("data/raw/futures_manifest.csv")


def third_friday(year: int, month: int) -> date:
    """The third Friday always falls between the 15th and the 21st."""
    d = date(year, month, 15)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def standard_expiry(year: int, month: int) -> date:
    """VIX futures expire on the Wednesday 30 days before the third Friday
    of the following month. Holidays can move this one or two days earlier."""
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
    return third_friday(next_year, next_month) - timedelta(days=30)


def candidate_links(year: int, month: int) -> list[tuple[str, date | None]]:
    """Links to try for one contract, most likely first."""
    expiry = standard_expiry(year, month)
    # New-style links: the standard date first, then one and two days
    # earlier (holidays can move the expiry).
    new_links = [(NEW_URL.format(day=(expiry - timedelta(days=k)).isoformat()),
                  expiry - timedelta(days=k)) for k in (0, 1, 2)]
    if year <= LAST_ARCHIVE_YEAR:
        # Old contracts: try the archive first. Some late-2013 contracts are
        # only in the new folder, so fall back to new-style links.
        code = MONTH_CODES[month - 1]
        return [(OLD_URL.format(code=code, yy=f"{year % 100:02d}"), None)] + new_links
    return new_links


def fetch_csv(session: requests.Session, url: str) -> str | None:
    """Return the file's text if it is a real futures CSV, otherwise None."""
    try:
        resp = session.get(url, timeout=30)
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None
    text = resp.text.strip()
    # A real file starts with the column names; error pages are HTML.
    if not text or "Settle" not in text.splitlines()[0]:
        return None
    return text + "\n"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    today = date.today()

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0"})

    records = []
    for year in range(FIRST_YEAR, today.year + 2):
        for month in range(1, 13):
            expiry_guess = standard_expiry(year, month)
            label = f"{year}-{month:02d}"
            out_file = OUT_DIR / f"VX_{year}_{month:02d}.csv"

            # Contracts more than ~10 months away are not listed yet.
            if expiry_guess > today + timedelta(days=300):
                continue

            # Already downloaded and already expired: nothing can change.
            if out_file.exists() and expiry_guess < today - timedelta(days=5):
                records.append({"contract": label, "status": "skipped (have it)",
                                "url": "", "file_expiry": "", "rows": ""})
                continue

            status, used_url, file_expiry, rows = "missing", "", "", 0
            for url, day in candidate_links(year, month):
                text = fetch_csv(session, url)
                time.sleep(0.2)          # be polite to Cboe's servers
                if text is None:
                    continue
                out_file.write_text(text)
                status, used_url = "downloaded", url
                file_expiry = day.isoformat() if day else ""
                rows = max(len(text.splitlines()) - 1, 0)
                break

            print(f"  {label}: {status}" + (f" ({rows} rows)" if rows else ""))
            records.append({"contract": label, "status": status, "url": used_url,
                            "file_expiry": file_expiry, "rows": rows})

    manifest = pd.DataFrame(records)
    manifest.to_csv(MANIFEST, index=False)

    counts = manifest["status"].value_counts()
    print("\nSummary:")
    for status, n in counts.items():
        print(f"  {status}: {n}")

    # Missing contracts before mid-2004 are normal (trading started in 2004).
    missing = manifest[(manifest["status"] == "missing")
                       & (manifest["contract"] >= "2005-01")]
    if len(missing):
        print("\nMissing after 2004 (check these on Cboe's website by hand):")
        print("  " + ", ".join(missing["contract"]))
    print(f"\nFiles are in {OUT_DIR}/  and the list is in {MANIFEST}")


if __name__ == "__main__":
    main()
