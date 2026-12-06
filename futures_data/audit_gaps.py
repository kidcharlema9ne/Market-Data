"""Read-only audit of the stitched futures table in R2: which markets stopped updating, and where every market has holes.

Reads marketparquet/futures_current/futures_prices_current.parquet (the table recent-prices.yml keeps current) and writes
  futures_data/gap_audit_report.md   (readable summary)
  futures_data/gap_audit_holes.csv   (every run of missing weekdays, per market)
Changes nothing in R2.

A "hole" is a run of weekdays between a market's first and last day on which that market has no row although at least
MIN_PEERS other markets do. One-day holes are mostly that market's exchange holiday (Eurex on 1 May, ICE Europe on UK bank
holidays), so the report counts them but only lists runs of 2 or more weekdays by name.
Env: R2_ENDPOINT_URL, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY.
"""
import os
from io import BytesIO

import boto3
import pandas as pd
import pyarrow.parquet as pq

BUCKET = "insider-research"
KEY = "marketparquet/futures_current/futures_prices_current.parquet"
MIN_PEERS = 20
HERE = os.path.dirname(os.path.abspath(__file__))


def load():
    s3 = boto3.client("s3", endpoint_url=os.environ["R2_ENDPOINT_URL"], aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
                      aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"], region_name="auto")
    raw = s3.get_object(Bucket=BUCKET, Key=KEY)["Body"].read()
    t = pq.read_table(BytesIO(raw)).to_pandas()
    t["file_date"] = pd.to_datetime(t["file_date"])
    return t


def main():
    t = load()
    first, last = t["file_date"].min(), t["file_date"].max()
    per_day = t.groupby("file_date")["symbol"].nunique()
    weekdays = pd.bdate_range(first, last)
    peers = per_day.reindex(weekdays).fillna(0).astype(int)

    holes = []
    for sym, g in t.groupby("symbol"):
        have = set(g["file_date"])
        lo, hi = g["file_date"].min(), g["file_date"].max()
        run = []
        for d in pd.bdate_range(lo, hi):
            if d not in have and peers[d] >= MIN_PEERS:
                run.append(d)
                continue
            if run:
                holes.append((sym, run[0], run[-1], len(run), int(peers[run].min()), int(peers[run].max())))
                run = []
        if run:
            holes.append((sym, run[0], run[-1], len(run), int(peers[run].min()), int(peers[run].max())))
    h = pd.DataFrame(holes, columns=["symbol", "first_missing", "last_missing", "weekdays", "peers_min", "peers_max"])
    h.to_csv(os.path.join(HERE, "gap_audit_holes.csv"), index=False, date_format="%Y-%m-%d")

    newest = t.groupby("symbol")["file_date"].agg(["min", "max", "count"])
    stale = newest[newest["max"] < last - pd.Timedelta(days=7)]
    zero_days = [d.date() for d in weekdays if peers[d] == 0]
    med = per_day.rolling(21, center=True, min_periods=5).median()
    partial = per_day[per_day < 0.8 * med]
    multi = h[h["weekdays"] >= 2].sort_values(["weekdays", "symbol"], ascending=[False, True])
    single = h[h["weekdays"] == 1]

    out = ["# Futures gap audit (read-only)", "",
           f"Table: {len(t):,} rows, {t['symbol'].nunique()} markets, {first:%Y-%m-%d} to {last:%Y-%m-%d}.", "",
           f"Markets with a bar on the newest day ({last:%Y-%m-%d}): {int((t['file_date'] == last).sum())} of {t['symbol'].nunique()}.", ""]
    out += ["## Markets that stopped updating (newest bar more than 7 days old)", "",
            "| market | first day | newest day | bars |", "|---|---|---|---|"]
    out += [f"| {s} | {r['min']:%Y-%m-%d} | {r['max']:%Y-%m-%d} | {int(r['count'])} |" for s, r in stale.iterrows()] or ["| none | | | |"]
    out += ["", f"## Weekdays with no bars for any market ({len(zero_days)})", "",
            ", ".join(str(d) for d in zero_days) or "none", "",
            f"## Days when fewer than 80% of the usual markets have a bar ({len(partial)})", "",
            "| day | markets with a bar | usual |", "|---|---|---|"]
    out += [f"| {d:%Y-%m-%d} | {n} | {int(med[d])} |" for d, n in partial.items()]
    out += ["", f"## Holes of 2 or more weekdays in a row ({len(multi)} runs in {multi['symbol'].nunique()} markets)", "",
            "| market | first missing | last missing | weekdays | markets with a bar those days |", "|---|---|---|---|---|"]
    out += [f"| {r.symbol} | {r.first_missing:%Y-%m-%d} | {r.last_missing:%Y-%m-%d} | {r.weekdays} | {r.peers_min}-{r.peers_max} |"
            for r in multi.head(400).itertuples()]
    out += ["", f"## One-day holes: {len(single)} in {single['symbol'].nunique()} markets (mostly exchange holidays; full list in gap_audit_holes.csv)", ""]
    by_year = single.groupby(single["first_missing"].dt.year).size()
    out += [f"- {y}: {n}" for y, n in by_year.items()]
    open(os.path.join(HERE, "gap_audit_report.md"), "w").write("\n".join(out) + "\n")
    print("\n".join(out[:60]))


if __name__ == "__main__":
    main()
