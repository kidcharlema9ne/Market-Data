"""Flag a contract switch in a short-term rate future that the vendor did not price-adjust (added 2 Jan 2027, asked for by Michael).

Why: in Nov and Dec 2026 the vendor moved ZQ, SR1, SR3, ER, FEU3 and SO3 to a later contract without listing the roll. The jump is about 0.3
percent, far below the 15 percent seam check in daily_update.py, but it is 10 to 25 normal daily ranges for these markets, so systems
book a loss that never happened.
Rule: today's open is at least 5 average daily ranges (20 days, never less than 0.005) AND at least 0.03 points from the previous close.
A real surprise (for example a Federal Reserve shock) can also be flagged: it is a request to look, nothing is changed here.
To repair a real one: add a row to futures_data/manual_rolls.csv and run the workflow futures-manual-fill.yml.
Each market and day is reported once; reported ones are kept in futures_data/rate_switch_flags.csv. Writes new=true/false and message to
$GITHUB_OUTPUT.
Usage: python futures_data/check_rate_switches.py [--file prices/futures_recent.csv.gz] [--sessions 10] [--dry-run]
"""
import argparse
import os

import pandas as pd

MARKETS = {"ZQ": "Fed funds", "SR1": "1-month SOFR", "SR3": "3-month SOFR", "ER": "Euribor", "FEU3": "Euribor (second listing)", "SO3": "UK SONIA"}
RANGES, POINTS, FLOOR = 5.0, 0.03, 0.005
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rate_switch_flags.csv")
COLS = ["symbol", "file_date", "previous_close", "open", "jump", "normal_ranges"]


def find(prices, sessions):
    recent = set(sorted(prices["file_date"].unique())[-sessions:])
    rows = []
    for sym in MARKETS:
        g = prices[(prices["symbol"] == sym) & (prices[["open", "close"]] > 0).all(axis=1)].sort_values("file_date")
        usual = (g["high"] - g["low"]).rolling(20, min_periods=10).mean().shift().clip(lower=FLOOR)
        before = g["close"].shift()
        jump = g["open"] - before
        hit = g["file_date"].isin(recent) & (jump.abs() >= POINTS - 1e-9) & (jump.abs() >= RANGES * usual)
        for i in g.index[hit]:
            rows.append([sym, g.at[i, "file_date"], round(before[i], 4), round(g.at[i, "open"], 4), round(jump[i], 4), round(abs(jump[i]) / usual[i], 1)])
    return pd.DataFrame(rows, columns=COLS)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--file", default="prices/futures_recent.csv.gz")
    p.add_argument("--sessions", type=int, default=10)
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    prices = pd.read_csv(a.file, dtype={"file_date": str})
    missing = [s for s in MARKETS if s not in set(prices["symbol"])]
    if missing:
        print(f"::warning::Rate markets missing from the price file: {missing}")
    found = find(prices, a.sessions)
    old = pd.read_csv(LOG, dtype={"file_date": str}) if os.path.exists(LOG) else pd.DataFrame(columns=COLS)
    seen = set(zip(old["symbol"], old["file_date"]))
    new = found[[(s, d) not in seen for s, d in zip(found["symbol"], found["file_date"])]]
    print(found.to_string(index=False) if len(found) else "no unexplained jump in the short-term rate markets")
    message = "; ".join(f"{MARKETS[r.symbol]} {r.file_date}: {r.previous_close} to {r.open}" for r in new.itertuples())
    if len(new) and not a.dry_run:
        (pd.concat([old, new]) if len(old) else new).to_csv(LOG, index=False)
        print(f"::warning::Possible missed contract switch: {message}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out and not a.dry_run:
        open(out, "a").write(f"new={'true' if len(new) else 'false'}\nmessage={message}\n")


if __name__ == "__main__":
    main()
