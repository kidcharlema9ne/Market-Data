"""Export the AI-Economic-Intelligence stock universe from the MarketParquet archive in R2.

Why this exists: the R2 keys live only in this repo, and MarketParquet's license forbids public hosting of the raw bars
(this repo is public). So this script writes the extract into a checkout of the PRIVATE AI-Economic-Intelligence repo,
and the workflow pushes it there with a fine-grained token. Nothing price-related is written to this repo.

Usage: python ai_universe_export/export.py UNIVERSE_YAML OUT_DIR [START_DATE]
  UNIVERSE_YAML  config/universe.yaml from the AI repo (single source of truth for the ticker list)
  OUT_DIR        data/raw/market_data inside the AI repo checkout
  START_DATE     first session to export (default 2019-01-01, the spec's backfill start)

Output (in OUT_DIR):
  daily/YYYY-MM.csv.gz  every column MarketParquet provides for the universe tickers, one file per month,
                        plus file_date (the archive file the row came from) and dataset (stock_daily or etf_daily)
  coverage.json         per ticker: first and last session, rows, sessions missing versus the archive calendar;
                        tickers the archive does not carry are listed as not_in_archive (never silently filled)
Incremental: only months that are missing, belong to the newest two archive months, or whose ticker list changed
are rebuilt, so a normal day reads about 40 small files from R2.
"""
import concurrent.futures as cf
import gzip
import hashlib
import io
import json
import os
import sys
from datetime import datetime, timezone

import pandas as pd
import pyarrow.parquet as pq
import yaml

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from r2_storage import BUCKET, client  # noqa: E402

DATASETS = ("stock_daily", "etf_daily")


def universe(path):
    cfg = yaml.safe_load(open(path))
    syms = set(cfg.get("benchmarks") or [])
    for names in (cfg.get("baskets") or {}).values():
        syms.update(str(s) for s in names)
    return sorted(syms)


def list_dates(storage, dataset, start):
    out, token = {}, None
    while True:
        kw = {"Bucket": BUCKET, "Prefix": f"marketparquet/{dataset}/"}
        if token:
            kw["ContinuationToken"] = token
        page = storage.list_objects_v2(**kw)
        for obj in page.get("Contents", []):
            day = obj["Key"].rsplit("/", 1)[-1].removesuffix(".parquet")
            if len(day) == 10 and day >= start:
                out[day] = obj["Key"]
        if not page.get("IsTruncated"):
            return out
        token = page["NextContinuationToken"]


def read_day(storage, dataset, day, key, syms):
    data = storage.get_object(Bucket=BUCKET, Key=key)["Body"].read()
    table = pq.read_table(io.BytesIO(data), filters=[("symbol", "in", syms)])
    df = table.to_pandas()
    if "date" not in df.columns and "timestamp" in df.columns:
        df["date"] = df["timestamp"]
    df["date"] = df["date"].astype(str).str[:10]
    df["file_date"] = day
    df["dataset"] = dataset
    return df


def main(universe_path, out_dir, start="2019-01-01"):
    syms = universe(universe_path)
    sym_hash = hashlib.sha256(",".join(syms).encode()).hexdigest()[:16]
    storage = client()
    keys = {ds: list_dates(storage, ds, start) for ds in DATASETS}
    calendar = sorted(set(keys["stock_daily"]) | set(keys["etf_daily"]))
    if not calendar:
        raise SystemExit("No MarketParquet files found in R2 for the requested window")
    months = sorted({d[:7] for d in calendar})
    daily_dir = os.path.join(out_dir, "daily")
    os.makedirs(daily_dir, exist_ok=True)
    cov_path = os.path.join(out_dir, "coverage.json")
    old = json.load(open(cov_path)) if os.path.exists(cov_path) else {}
    rebuild_all = old.get("universe_hash") != sym_hash
    todo = [m for m in months if rebuild_all or m in months[-2:]
            or not os.path.exists(os.path.join(daily_dir, f"{m}.csv.gz"))]
    print(f"{len(syms)} tickers, archive {calendar[0]}..{calendar[-1]} ({len(calendar)} sessions), "
          f"rebuilding {len(todo)} of {len(months)} months{' (ticker list changed)' if rebuild_all else ''}", flush=True)

    jobs = [(ds, d, k) for ds in DATASETS for d, k in keys[ds].items() if d[:7] in todo]
    frames = []
    with cf.ThreadPoolExecutor(16) as pool:
        futs = [pool.submit(read_day, client(), ds, d, k, syms) for ds, d, k in jobs]
        for i, f in enumerate(cf.as_completed(futs), 1):
            frames.append(f.result())
            if i % 200 == 0:
                print(f"read {i}/{len(jobs)} files", flush=True)
    new = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["symbol", "date"])
    # A ticker can appear in both datasets only if MarketParquet lists it twice; keep the stock row and say so.
    dup = new.duplicated(["symbol", "date"], keep=False)
    if dup.any():
        print(f"NOTE: {new[dup].symbol.nunique()} ticker(s) in both stock and ETF files; keeping stock_daily rows", flush=True)
        new = new.sort_values("dataset").drop_duplicates(["symbol", "date"], keep="last")  # "stock_daily" sorts after "etf_daily"
    for m in todo:
        part = new[new["date"].str[:7] == m].sort_values(["symbol", "date"])
        path = os.path.join(daily_dir, f"{m}.csv.gz")
        buf = io.BytesIO()
        with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:  # mtime=0: identical data gives identical bytes, no empty commits
            gz.write(part.to_csv(index=False).encode())
        if not os.path.exists(path) or open(path, "rb").read() != buf.getvalue():
            open(path, "wb").write(buf.getvalue())

    # Coverage over the whole export (all month files), so gaps anywhere are visible.
    allrows = pd.concat([pd.read_csv(os.path.join(daily_dir, f), usecols=["symbol", "date"])
                         for f in sorted(os.listdir(daily_dir)) if f.endswith(".csv.gz")], ignore_index=True)
    per = {}
    for s in syms:
        d = sorted(allrows.loc[allrows.symbol == s, "date"].astype(str))
        if not d:
            per[s] = {"status": "not_in_archive"}
            continue
        expected = [x for x in calendar if d[0] <= x <= calendar[-1]]
        missing = sorted(set(expected) - set(d))
        per[s] = {"status": "ok" if not missing and d[-1] == calendar[-1] else "gaps",
                  "first": d[0], "last": d[-1], "rows": len(d), "missing_sessions": len(missing),
                  "missing_sample": missing[-10:]}
    cov = {"exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": "MarketParquet via R2 (Market-Data repo)",
           "license_note": "Internal research use only. Do not publish these bars outside the private repo.",
           "archive_first": calendar[0], "archive_last": calendar[-1], "sessions": len(calendar),
           "universe_hash": sym_hash, "tickers": per}
    json.dump(cov, open(cov_path, "w"), indent=1, sort_keys=True)
    bad = {k: v["status"] for k, v in per.items() if v["status"] != "ok"}
    print(f"done: newest session {calendar[-1]}; tickers not ok: {bad or 'none'}")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
