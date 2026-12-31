"""Build the futures correlation tables in correlations/ from prices/futures_recent.csv.gz (no keys needed).

Correlation of daily close-to-close percent changes over the last 21, 63 and 252 trading days (one month, three months, one year).
Every window ends on the newest day in the price file. Each pair uses the days both markets traded; a pair needs
at least 80 percent of the window, otherwise the cell is left blank. Micro contracts are not listed separately:
they move with the full-size market (see ALIASES). Run by recent-prices.yml after the daily price update.
"""
import csv
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PRICES = ROOT / "prices" / "futures_recent.csv.gz"
OUT = ROOT / "correlations"
WINDOWS = {"1m": 21, "3m": 63, "1y": 252}
MAX_GAP_DAYS = 5   # a change spanning a longer hole in the price file is not counted

# (your symbol, price-file symbol, plain name)
MARKETS = [
    ("ES", "ES", "S&P 500"), ("NQ", "NQ", "Nasdaq 100"), ("RTY", "RTY", "Russell 2000"), ("YM", "YM", "Dow"),
    ("MME", "MME", "Emerging market stocks"), ("VX", "VX", "VIX"),
    ("ZT", "ZT", "2-year note"), ("ZF", "ZF", "5-year note"), ("ZN", "ZN", "10-year note"), ("TN", "TN", "Ultra 10-year"),
    ("ZB", "US", "30-year bond"), ("UB", "UB", "Ultra bond"), ("ZQ", "ZQ", "Fed funds"), ("SR1", "SR1", "1-month SOFR"),
    ("SR3", "SR3", "3-month SOFR"),
    ("DX", "DX", "Dollar index"), ("6E", "E6", "Euro"), ("6J", "J1", "Japanese yen"), ("6B", "B6", "British pound"),
    ("6S", "E1", "Swiss franc"), ("6C", "AD", "Canadian dollar"), ("6A", "A6", "Australian dollar"),
    ("6N", "N6", "New Zealand dollar"), ("6M", "MP", "Mexican peso"), ("6L", "BR", "Brazilian real"),
    ("6Z", "T6", "South African rand"),
    ("BTC", "BTC", "Bitcoin"), ("MET", "MET", "Ether"),
    ("GC", "GC", "Gold"), ("SI", "SI", "Silver"), ("PL", "PL", "Platinum"), ("PA", "PA", "Palladium"),
    ("HG", "HG", "Copper"), ("ALI", "ALI", "Aluminum"), ("HRC", "HRC", "Steel (hot-rolled coil)"),
    ("CL", "CL", "WTI crude"), ("BZ", "BZ", "Brent crude (NYMEX)"), ("B", "B", "Brent crude (ICE)"),
    ("HO", "HO", "Heating oil"), ("RB", "RB", "Gasoline"), ("NG", "NG", "Natural gas"),
    ("ZC", "ZC", "Corn"), ("ZW", "ZW", "Chicago wheat"), ("KE", "KE", "Kansas City wheat"), ("ZS", "ZS", "Soybeans"),
    ("ZM", "ZM", "Soybean meal"), ("ZL", "ZL", "Soybean oil"), ("ZO", "ZO", "Oats"), ("ZR", "ZR", "Rough rice"),
    ("RS", "RS", "Canola"),
    ("LE", "LE", "Live cattle"), ("GF", "GF", "Feeder cattle"), ("HE", "HE", "Lean hogs"),
    ("DC", "DC", "Class III milk"), ("CSC", "CSC", "Cheese"),
    ("CC", "CC", "Cocoa (New York)"), ("C", "C", "Cocoa (London)"), ("KC", "KC", "Coffee (arabica)"),
    ("RM", "RM", "Coffee (robusta)"), ("SB", "SB", "Sugar"), ("CT", "CT", "Cotton"), ("OJ", "OJ", "Orange juice"),
]
ALIASES = {"MES": "ES", "MNQ": "NQ", "M2K": "RTY", "MYM": "YM", "MBT": "BTC", "MCL": "CL", "MHNG": "NG",
           "QG": "NG", "MGC": "GC", "SIL": "SI", "MHG": "HG"}


def main():
    raw = pd.read_csv(PRICES, parse_dates=["file_date"])
    changes, stale = {}, []
    newest = raw["file_date"].max()
    for label, symbol, _ in MARKETS:
        s = raw[raw["symbol"] == symbol].drop_duplicates("file_date", keep="last").set_index("file_date")["close"].sort_index()
        s = s[s > 0]
        if s.empty or (newest - s.index[-1]).days > MAX_GAP_DAYS:
            stale.append(label)
        gap = s.index.to_series().diff().dt.days
        changes[label] = s.pct_change().where(gap <= MAX_GAP_DAYS)
    table = pd.DataFrame(changes).sort_index()
    # trading days = days on which most markets have a price (drops exchange-only holiday rows)
    table = table[table.notna().sum(axis=1) >= len(MARKETS) / 2]

    OUT.mkdir(exist_ok=True)
    matrices = {}
    for name, n in WINDOWS.items():
        m = table.tail(n).corr(min_periods=int(np.ceil(n * 0.8)))
        matrices[name] = m
        m.round(2).to_csv(OUT / f"matrix_{name}.csv", index_label="market")

    labels = [m[0] for m in MARKETS]
    names = {m[0]: m[2] for m in MARKETS}
    fmt = lambda v: "" if pd.isna(v) else f"{v:+.2f}"

    # one row per pair in both directions, so "grep '^ZN,'" returns every correlation for ZN
    with open(OUT / "pairs.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["market", "other", "corr_1m", "corr_3m", "corr_1y", "as_of"])
        for a in labels:
            for b in labels:
                if a != b:
                    w.writerow([a, b] + [fmt(matrices[k].loc[a, b]) for k in WINDOWS] + [newest.date()])

    lines = ["# Closest relatives of each market", "",
             f"Prices through {newest.date()}. Each number is 1 month / 3 months / 1 year. "
             "Ranked by the 3-month figure. +1 means they move together, -1 means opposite, 0 means unrelated.", ""]
    if stale:
        lines += [f"**Stale prices, do not trust:** {', '.join(stale)}", ""]
    for a in labels:
        rank = matrices["3m"][a].drop(a).dropna().sort_values(ascending=False)
        show = lambda b: f"{b} " + " / ".join(fmt(matrices[k].loc[a, b]) or "n/a" for k in WINDOWS)
        lines += [f"## {a}: {names[a]}", "",
                  "Moves with: " + "; ".join(show(b) for b in rank.head(5).index), "",
                  "Moves against: " + ("; ".join(show(b) for b in rank[rank < 0].tail(5).index[::-1]) or "none"), ""]
    (OUT / "BY_MARKET.md").write_text("\n".join(lines))

    (OUT / "README.md").write_text(f"""# Futures correlation tables

**Prices through {newest.date()}.** Look numbers up here; do not recalculate them.

- `pairs.csv`: one row per pair with the 1-month, 3-month and 1-year figures. All of ZN: `grep '^ZN,' pairs.csv`
- `BY_MARKET.md`: for each market, the five it moves with most and the five it moves against most.
- `matrix_1m.csv`, `matrix_3m.csv`, `matrix_1y.csv`: the full square grids.

Method: correlation of daily close-to-close percent changes; 1 month = 21 trading days, 3 months = 63, 1 year = 252. Blank = not enough data.
Bonds are price changes, so a positive number with ZN means moving with bond prices (opposite to yields).
Currency futures are quoted in dollars per unit, so 6J up means the yen is stronger.
Micros use the full-size market: {", ".join(f"{k}={v}" for k, v in ALIASES.items())}.
Stale markets: {", ".join(stale) or "none"}.

Daily surprises (one market's move against another's): `SURPRISES.md` and `surprise_pairs.csv`, built by `futures_data/build_pair_surprise.py`.

Built by `futures_data/build_correlations.py`, run by the `recent-prices.yml` job after each price update.
""")
    print(f"{len(labels)} markets, prices through {newest.date()}, {len(table)} trading days, stale: {stale}")


if __name__ == "__main__":
    main()
