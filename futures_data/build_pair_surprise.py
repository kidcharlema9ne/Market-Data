"""Daily "pair surprise score": how unusual was market A's move, given what market B did? (no keys needed)

For each ordered pair, the 63 trading days BEFORE the newest day give A's usual move for any move of B
(a straight-line fit) and the typical miss (standard deviation of the misses).
score = (A's actual move - A's usual move) / typical miss, for the newest day.
Only pairs whose correlation over those same 63 days is at least 0.6 either way and no more than 0.98 are kept.
Markets come from build_correlations.py. Run by recent-prices.yml after the daily price update.
"""
import csv

import numpy as np
import pandas as pd

from build_correlations import MARKETS, MAX_GAP_DAYS, OUT, PRICES

WINDOW = 63
MIN_DAYS = 51          # 80 percent of the window
LOW, HIGH = 0.6, 0.98
TOP = 15


def load():
    raw = pd.read_csv(PRICES, parse_dates=["file_date"])
    changes, previous = {}, {}
    for label, symbol, _ in MARKETS:
        s = raw[raw["symbol"] == symbol].drop_duplicates("file_date", keep="last").set_index("file_date")["close"].sort_index()
        s = s[s > 0]
        dates = s.index.to_series()
        changes[label] = s.pct_change().where(dates.diff().dt.days <= MAX_GAP_DAYS)
        previous[label] = dates.shift()
    table = pd.DataFrame(changes).sort_index()
    table = table[table.notna().sum(axis=1) >= len(MARKETS) / 2]
    return table, previous


def score_pairs(table, previous):
    day = table.index[-1]
    past, today = table.iloc[-WINDOW - 1:-1], table.iloc[-1]
    rows = []
    for a, _, _ in MARKETS:
        for b, _, _ in MARKETS:
            if a == b or pd.isna(today[a]) or pd.isna(today[b]) or previous[a][day] != previous[b][day]:
                continue   # both must have traded today, measured from the same earlier day
            d = past[[a, b]].dropna()
            if len(d) < MIN_DAYS or d[a].std() == 0 or d[b].std() == 0:
                continue
            corr = d[a].corr(d[b])
            if not LOW <= abs(corr) <= HIGH:
                continue
            slope, base = np.polyfit(d[b], d[a], 1)
            miss = (d[a] - (base + slope * d[b])).std()
            usual = base + slope * today[b]
            rows.append({"market": a, "other": b, "score": (today[a] - usual) / miss, "correlation": corr,
                         "market_move_pct": today[a] * 100, "other_move_pct": today[b] * 100,
                         "usual_move_pct": usual * 100, "typical_miss_pct": miss * 100, "as_of": day.date()})
    return rows


def main():
    table, previous = load()
    rows = score_pairs(table, previous)
    day = table.index[-1].date()
    OUT.mkdir(exist_ok=True)
    columns = ["market", "other", "score", "correlation", "market_move_pct", "other_move_pct",
               "usual_move_pct", "typical_miss_pct", "as_of"]
    with open(OUT / "surprise_pairs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, columns, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: f"{v:.3f}" if isinstance(v, float) else v for k, v in r.items()})

    names = {m[0]: m[2] for m in MARKETS}
    top, seen = [], set()
    for r in sorted(rows, key=lambda r: -abs(r["score"])):
        pair = frozenset((r["market"], r["other"]))
        if pair not in seen:            # list each pair once, from its more surprising side
            seen.add(pair)
            top.append(r)
    lines = ["# Biggest pair surprises", "",
             f"**Moves on {day}.** A score of +2 means the first market did better than usual, given the second "
             "market's move, by twice its typical miss. -2 means worse by the same amount.", "",
             "| Market | Compared with | Score | It moved | Other moved | Usual for that |",
             "|---|---|---|---|---|---|"]
    lines += [f"| {names[r['market']]} | {names[r['other']]} | {r['score']:+.1f} | {r['market_move_pct']:+.2f}% "
              f"| {r['other_move_pct']:+.2f}% | {r['usual_move_pct']:+.2f}% |" for r in top[:TOP]]
    lines += ["", f"Every qualifying pair ({len(rows)} rows, both directions) is in `surprise_pairs.csv`. "
              "All of platinum: `grep '^PL,' surprise_pairs.csv`. A pair that is missing did not qualify "
              "(63-day correlation under 0.6 or over 0.98, or no price for both that day).", ""]
    (OUT / "SURPRISES.md").write_text("\n".join(lines))
    print(f"{len(rows)} rows, {len(seen)} pairs, moves on {day}")


if __name__ == "__main__":
    main()
