"""Fill recent multi-day holes in the stitched futures table from free Yahoo continuous bars, only where Yahoo provably matches the vendor.

For every market with a hole of MIN_RUN or more weekdays that ended within LOOKBACK_DAYS (other markets had bars on those days):
  1. Look up Yahoo's continuous contract (price symbol -> Yahoo root -> "ROOT=F").
  2. Compare the stored vendor close with Yahoo's close on up to ANCHORS days on each side of the hole.
     Both sides need at least 3 shared days, each side's ratios must agree within SPREAD_MAX, and the two sides must agree with each
     other within SIDE_DIFF_MAX (so Yahoo is on the same contract and price level before and after the hole).
  3. Fill each hole day Yahoo has a bar for with Yahoo's open/high/low/close times that ratio (source yahoo_exact when the ratio is 1,
     otherwise yahoo_scaled). A day-to-day close move above MAX_MOVE anywhere in the filled stretch rejects that market.
Nothing is written unless APPLY=1; the old table is first copied to futures_prices_current.before-yahoo-fill.parquet.
Always writes futures_data/auto_fill_report.md and futures_data/auto_fill_rows.csv. Sets updated=true/false in $GITHUB_OUTPUT.
Env: R2_ENDPOINT_URL, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY; optional APPLY=1.
"""
import os
from io import BytesIO

import boto3
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import yfinance as yf

BUCKET = "insider-research"
KEY = "marketparquet/futures_current/futures_prices_current.parquet"
BACKUP_KEY = "marketparquet/futures_current/futures_prices_current.before-yahoo-fill.parquet"
HERE = os.path.dirname(os.path.abspath(__file__))
LOOKBACK_DAYS = 90
MIN_RUN = 3
MIN_PEERS = 20
ANCHORS = 5
SPREAD_MAX = 0.008
SIDE_DIFF_MAX = 0.006
MAX_MOVE = 0.10
SCALE_MAX = 0.05   # a bigger rescale means Yahoo is on a different contract month; do not fill
# vendor price symbol -> Yahoo root, where they differ (the reverse of the report's PRICE_ROOTS)
YAHOO_ROOT = {"A6": "6A", "B6": "6B", "AD": "6C", "E6": "6E", "J1": "6J", "BR": "6L", "MP": "6M", "N6": "6N", "E1": "6S",
              "US": "ZB", "BTC": "BTC", "LBS": "LBR"}
PRICE = ["open", "high", "low", "close"]


def set_output(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        open(path, "a").write("".join(f"{k}={str(v).lower()}\n" for k, v in kv.items()))


def find_holes(table):
    last = pd.Timestamp(table["file_date"].max())
    days = pd.bdate_range(table["file_date"].min(), last)
    peers = table.groupby("file_date")["symbol"].nunique().reindex(days.strftime("%Y-%m-%d")).fillna(0)
    holes = []
    for sym, g in table.groupby("symbol"):
        have = set(g["file_date"])
        run = []
        for d in pd.bdate_range(g["file_date"].min(), g["file_date"].max()):
            ds = d.strftime("%Y-%m-%d")
            if ds not in have and peers[ds] >= MIN_PEERS:
                run.append(ds)
                continue
            if len(run) >= MIN_RUN and pd.Timestamp(run[-1]) >= last - pd.Timedelta(days=LOOKBACK_DAYS):
                holes.append((sym, run))
            run = []
        if len(run) >= MIN_RUN and pd.Timestamp(run[-1]) >= last - pd.Timedelta(days=LOOKBACK_DAYS):
            holes.append((sym, run))
    return holes


def main():
    s3 = boto3.client("s3", endpoint_url=os.environ["R2_ENDPOINT_URL"], aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
                      aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"], region_name="auto")
    raw = s3.get_object(Bucket=BUCKET, Key=KEY)["Body"].read()
    table = pq.read_table(BytesIO(raw)).to_pandas()
    table["file_date"] = pd.to_datetime(table["file_date"]).dt.strftime("%Y-%m-%d")
    holes = find_holes(table)
    print(f"{len(holes)} recent holes in {len({s for s, _ in holes})} markets")
    report = ["# Yahoo gap fill", "", f"Mode: {'APPLY' if os.environ.get('APPLY') == '1' else 'report only (nothing written)'}.",
              f"Holes of {MIN_RUN}+ weekdays ending in the last {LOOKBACK_DAYS} days: {len(holes)} in {len({s for s, _ in holes})} markets.", "",
              "| market | hole | result |", "|---|---|---|"]
    if not holes:
        open(os.path.join(HERE, "auto_fill_report.md"), "w").write("\n".join(report) + "\n")
        set_output(updated=False)
        return
    tickers = {s: f"{YAHOO_ROOT.get(s, s)}=F" for s, _ in holes}
    lo = (pd.Timestamp(min(r[0] for _, r in holes)) - pd.Timedelta(days=20)).strftime("%Y-%m-%d")
    hi = (pd.Timestamp(max(r[-1] for _, r in holes)) + pd.Timedelta(days=12)).strftime("%Y-%m-%d")
    data = yf.download(sorted(set(tickers.values())), start=lo, end=hi, auto_adjust=False, group_by="ticker", progress=False, threads=True)
    new_rows, filled = [], 0
    for sym, run in holes:
        tag = f"{run[0]} to {run[-1]} ({len(run)})"
        try:
            y = data[tickers[sym]].dropna(subset=["Close"]).copy()
        except Exception:
            y = pd.DataFrame()
        if y.empty:
            report.append(f"| {sym} | {tag} | no Yahoo data for {tickers[sym]} |")
            continue
        y.index = [i.strftime("%Y-%m-%d") for i in y.index]
        s = table[table["symbol"] == sym].set_index("file_date")
        before = [d for d in s.index if d < run[0] and d in y.index][-ANCHORS:]
        after = [d for d in s.index if d > run[-1] and d in y.index][:ANCHORS]
        if len(before) < 3 or len(after) < 3:
            report.append(f"| {sym} | {tag} | too few shared days with Yahoo (before {len(before)}, after {len(after)}) |")
            continue
        rb = [float(s.loc[d, "close"]) / float(y.loc[d, "Close"]) for d in before]
        ra = [float(s.loc[d, "close"]) / float(y.loc[d, "Close"]) for d in after]
        spread_b, spread_a = max(rb) / min(rb) - 1, max(ra) / min(ra) - 1
        mb, ma = sum(rb) / len(rb), sum(ra) / len(ra)
        if max(spread_b, spread_a) > SPREAD_MAX or abs(mb / ma - 1) > SIDE_DIFF_MAX:
            report.append(f"| {sym} | {tag} | Yahoo is not on the vendor's level (ratio {mb:.4f} before, {ma:.4f} after, spreads {spread_b:.4f}/{spread_a:.4f}) |")
            continue
        scale = (mb + ma) / 2
        if abs(scale - 1) > SCALE_MAX:
            report.append(f"| {sym} | {tag} | rejected: Yahoo needs a {scale - 1:+.1%} rescale (probably a different contract month) |")
            continue
        exact = abs(scale - 1) < 0.0005
        if exact:
            scale = 1.0
        days = [d for d in run if d in y.index]
        if not days:
            report.append(f"| {sym} | {tag} | Yahoo has no bar on any hole day (market closed) |")
            continue
        closes = [float(s.loc[before[-1], "close"])] + [float(y.loc[d, "Close"]) * scale for d in days] + [float(s.loc[after[0], "close"])]
        worst = max(abs(b / a - 1) for a, b in zip(closes[:-1], closes[1:]) if a > 0)
        if worst > MAX_MOVE:
            report.append(f"| {sym} | {tag} | rejected: a {worst:.1%} day-to-day move in the filled stretch |")
            continue
        for d in days:
            b = y.loc[d]
            new_rows.append({"symbol": sym, "open": float(b["Open"]) * scale, "high": float(b["High"]) * scale, "low": float(b["Low"]) * scale,
                             "close": float(b["Close"]) * scale, "volume": float(b.get("Volume", 0) or 0), "file_date": d,
                             "rebase_factor": 1.0, "source": "yahoo_exact" if exact else "yahoo_scaled"})
        filled += 1
        report.append(f"| {sym} | {tag} | filled {len(days)} days ({'exact' if exact else f'scaled x{scale:.4f}'}, largest move {worst:.1%}) |")
    rows = pd.DataFrame(new_rows)
    rows.to_csv(os.path.join(HERE, "auto_fill_rows.csv"), index=False)
    report += ["", f"Markets filled: {filled}. Rows to add: {len(rows)}."]
    open(os.path.join(HERE, "auto_fill_report.md"), "w").write("\n".join(report) + "\n")
    print("\n".join(report))
    if rows.empty or os.environ.get("APPLY") != "1":
        set_output(updated=False)
        return
    out = pd.concat([table, rows[table.columns.intersection(rows.columns)]], ignore_index=True)
    out = out.drop_duplicates(["symbol", "file_date"], keep="first").sort_values(["symbol", "file_date"]).reset_index(drop=True)
    s3.copy_object(Bucket=BUCKET, Key=BACKUP_KEY, CopySource={"Bucket": BUCKET, "Key": KEY})
    buf = BytesIO()
    pq.write_table(pa.Table.from_pandas(out, preserve_index=False), buf)
    s3.put_object(Bucket=BUCKET, Key=KEY, Body=buf.getvalue())
    print(f"written: +{len(out) - len(table)} rows")
    set_output(updated=True)


if __name__ == "__main__":
    main()
