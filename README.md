# Vol Weather Report

A daily engine that decides whether to sell volatility (short), stay out (flat),
or buy it (long), built on free data and tested on history.

**Motivation.** On 5 February 2018 ("Volmageddon"), short-volatility products lost
more than 90% of their value in one day. Those products still trade. This project
asks whether simple, transparent rules can collect the volatility premium but step
aside before a blowup.

The full project guide (steps, formulas, timeline) is kept in our shared doc.

## How to rebuild the data

The `data/` folder is not on GitHub (it is in `.gitignore`). Anyone can rebuild it
by running the scripts below from the repo root, in this order.

```
pip3 install -r requirements.txt

# Volatility side
python3 src/download_cboe.py      # VIX, VIX9D, VIX3M, VVIX  -> data/raw/
python3 src/download_futures.py   # every monthly VIX futures contract -> data/raw/futures/
python3 src/build_futures.py      # stack and clean -> data/futures_long.parquet
python3 src/build_vix_side.py     # one row per day -> data/vix_side.parquet

# Market side
# (added by the Market & model workstream)
```

## Volatility side output: `data/vix_side.parquet`

One row per trading day, 26 Mar 2004 to today (5,713 days as of 8 Dec 2026).

| Column | Meaning |
| --- | --- |
| `vix`, `vix9d`, `vix3m`, `vvix` | Cboe volatility indexes, daily close |
| `c1`, `f1`, `t1` | Front VIX future: contract month, settle price, trading days to expiry |
| `c2`, `f2`, `t2` | Second VIX future: the same |
| `f30` | Blend of f1 and f2 with about one month (21 trading days) to expiry |

## Data notes

**Index start dates** (blank before these dates):

| Index | First day | Days |
| --- | --- | --- |
| VIX | 2 Jan 1990 | 9,333 |
| VVIX | 6 Mar 2006 | 5,163 |
| VIX3M | 18 Sep 2009 | 4,332 |
| VIX9D | 4 Jan 2011 | 4,006 |

Models that use all four indexes can only start in 2011; models using the VIX
alone can start in 1990.

**VIX futures**

- Source: Cboe Futures Exchange. Contracts up to 2013 come from the archive
  (`CFE_<month code><yy>_VX.csv`); later ones from the current site
  (`VX_<expiry date>.csv`). Some late-2013 contracts exist only on the current site.
- 276 monthly contracts downloaded (Mar 2004 to the contracts trading today).
  Weekly VIX futures are excluded on purpose.
- Not listed by Cboe, so not missing by mistake: five months in 2004, and
  Apr, Jul and Sep 2005 (early on, Cboe did not list every month).
- Prices use **Settle**, never Close. On expiry day Close is often 0; Settle is
  the official final settlement value.
- Rows where Settle is 0 (days before a contract really traded) are dropped.
- Some older files have an empty extra comma at the end of lines; it is ignored
  and no data is lost.
- Expiry: the last trading day in an expired contract's file. For contracts
  still trading, the standard rule (the Wednesday 30 days before the third
  Friday of the following month). 269 expiries fall on a Wednesday and 7 on a
  Tuesday, when a holiday (such as Good Friday or Juneteenth) moved them a day earlier.
- Trading days to expiry count weekdays only; exchange holidays are not
  removed, so `t1` and `t2` can be one day too high around holidays.
- The front contract is the nearest one with at least 1 trading day left, so
  on expiry day the next contract becomes the front.
- In 2004-2005 the front contract could be up to 45 trading days away, because
  not every month was listed.

**Checks that pass**

- No duplicate days; every day has a second contract.
- f30 lies between f1 and f2 on every day.
- The curve is in contango (f30 above VIX) on 84% of days.
- VIX closed at 37.32 on 5 Feb 2018 and 82.69 on 16 Mar 2020, with f1 below
  VIX on both days (backwardation).
- The curve had already flipped on Friday 2 Feb 2018 (VIX 17.31 > f1 15.62 > f2
  14.98), the trading day before Volmageddon.

**SVXY** (Market side to confirm the date and source): ProShares cut SVXY from
-1x to -0.5x leverage in late February 2018. Tests using SVXY must start after
that date or adjust the earlier period.
