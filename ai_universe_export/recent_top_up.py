"""Top up the AI universe with the sessions the MarketParquet plan does not deliver yet (same free chain Market-Data already uses
for its ETF and futures files: Yahoo query1, Yahoo query2, then Stooq; see futures_data/fetch_etf_prices.py).

Runs right after export.py, writing into the SAME private checkout (aiei/data/raw/market_data/daily/YYYY-MM.csv.gz). Nothing is written
to this public repo.

Rules (the AI repo's data rules, spec section on data quality):
  * Only sessions AFTER a ticker's last MarketParquet row are added; vendor rows are never replaced.
  * Every added row is labelled dataset = recent_top_up:<source>, so it is always visible where a price came from.
  * Continuity check: the source's closes on the last few vendor sessions must match the vendor's closes within 1 percent
    (catches split or dividend adjustment differences). If they do not match, that ticker is NOT topped up and the log says why.
  * Tickers the vendor does not carry at all (no overlap to check) get their history (about two years) from the free chain alone,
    labelled dataset = free_source:<source>, and coverage.json lists them as status free_source. One source per ticker, so no splicing.
  * Only settled sessions are added (never a running intraday price).
  * Idempotent: earlier top-up rows are removed and rebuilt each run, because export.py rewrites the newest vendor months.

Usage: python ai_universe_export/recent_top_up.py UNIVERSE_YAML OUT_DIR   (OUT_DIR = aiei/data/raw/market_data)
Never raises for a data problem; exits 0 so the rest of the pipeline runs. Exits 1 only if the files cannot be read or written.
"""
import gzip
import io
import os
import sys
from datetime import date

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "futures_data"))
import fetch_etf_prices as fe  # noqa: E402
from trading_days import NYSE_HOLIDAYS, expected_day, now_et  # noqa: E402

import yaml  # noqa: E402


def universe(path):
    """Same ticker list export.py uses: benchmarks plus every basket (config/universe.yaml is the single source of truth)."""
    cfg = yaml.safe_load(open(path))
    syms = set(cfg.get("benchmarks") or [])
    for names in (cfg.get("baskets") or {}).values():
        syms.update(str(x) for x in names)
    return sorted(syms)

CHAIN = [s for s in fe.SOURCES if s[0] in ("yahoo (query1)", "yahoo (query2)", "stooq")]
TOLERANCE = 0.01
CHECK_SESSIONS = 5
TAG = "recent_top_up"
TAG_FULL = "free_source"  # tickers the vendor does not carry at all: whole history from the free chain
TAGS = (TAG, TAG_FULL)


def read_vendor(daily_dir):
    frames = []
    for f in sorted(os.listdir(daily_dir)):
        if f.endswith(".csv.gz"):
            df = pd.read_csv(os.path.join(daily_dir, f))
            frames.append(df)
    if not frames:
        raise SystemExit("no vendor files to top up")
    allrows = pd.concat(frames, ignore_index=True)
    allrows["date"] = allrows["date"].astype(str).str[:10]
    is_top = allrows["dataset"].astype(str).str.startswith(TAGS)
    return allrows[~is_top].reset_index(drop=True), frames


def fetch_chain(sym, today, cutoff):
    notes = []
    for name, fn, _ in CHAIN:
        try:
            df = fn(sym)
            df = df[df["file_date"] <= cutoff.isoformat()].reset_index(drop=True)
            ok, why = fe.good(df, today)
            if ok:
                return name, fe.clean(df), notes
            notes.append(f"{name}: {why}")
        except Exception as exc:  # a failing source is a note, never a crash
            notes.append(f"{name}: {exc}")
    return None, None, notes


def main(universe_path, out_dir):
    daily_dir = os.path.join(out_dir, "daily")
    syms = universe(universe_path)
    vendor, _ = read_vendor(daily_dir)
    today = date.today()
    cutoff = expected_day(now_et(), NYSE_HOLIDAYS)
    added, report, full_history = [], [], {}
    for sym in syms:
        v = vendor[vendor["symbol"] == sym].sort_values("date")
        if v.empty:
            source, df, notes = fetch_chain(sym, today, cutoff)
            if df is None:
                report.append(f"{sym}: not carried by the vendor and no free source passed ({'; '.join(notes)})")
                continue
            new = df.rename(columns={"file_date": "date"}).copy()
            new.insert(0, "symbol", sym)
            new["file_date"] = new["date"]
            new["dataset"] = f"{TAG_FULL}:{source.split(' ')[0]}"
            added.append(new[["symbol", "date", "open", "high", "low", "close", "volume", "file_date", "dataset"]])
            full_history[sym] = {"source": source, "first": new["date"].iloc[0], "last": new["date"].iloc[-1], "rows": len(new)}
            report.append(f"{sym}: not carried by the vendor; {len(new)} sessions {new['date'].iloc[0]}..{new['date'].iloc[-1]} from {source} (no vendor overlap to check)")
            continue
        last_vendor = v["date"].iloc[-1]
        source, df, notes = fetch_chain(sym, today, cutoff)
        if df is None:
            report.append(f"{sym}: no source passed ({'; '.join(notes)})")
            continue
        # Continuity: compare closes on the last vendor sessions that the source also has.
        tail = v.tail(CHECK_SESSIONS)[["date", "close"]].merge(df[["file_date", "close"]], left_on="date", right_on="file_date",
                                                                  suffixes=("_vendor", "_source"))
        if tail.empty:
            report.append(f"{sym}: no overlapping sessions to check against {source}, not topped up")
            continue
        rel = ((tail["close_source"] - tail["close_vendor"]).abs() / tail["close_vendor"]).max()
        if rel > TOLERANCE:
            report.append(f"{sym}: {source} closes differ from vendor by {rel:.1%} on overlap, not topped up (possible split or adjustment difference)")
            continue
        new = df[df["file_date"] > last_vendor].copy()
        if new.empty:
            continue
        new = new.rename(columns={"file_date": "date"})
        new.insert(0, "symbol", sym)
        new["file_date"] = new["date"]
        new["dataset"] = f"{TAG}:{source.split(' ')[0]}"
        added.append(new[["symbol", "date", "open", "high", "low", "close", "volume", "file_date", "dataset"]])
        report.append(f"{sym}: +{len(new)} sessions {new['date'].iloc[0]}..{new['date'].iloc[-1]} from {source} (overlap max diff {rel:.2%})")

    # Rewrite month files: vendor rows untouched, previous top-up rows dropped, new top-up rows added.
    top = pd.concat(added, ignore_index=True) if added else pd.DataFrame(columns=["symbol", "date"])
    months = sorted(set(top["date"].str[:7])) if len(top) else []
    for m in months:
        path = os.path.join(daily_dir, f"{m}.csv.gz")
        base = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame(columns=vendor.columns)
        if len(base):
            base = base[~base["dataset"].astype(str).str.startswith(TAGS)]
        part = pd.concat([base, top[top["date"].str[:7] == m]], ignore_index=True).sort_values(["symbol", "date"])
        buf = io.BytesIO()
        with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
            gz.write(part.to_csv(index=False).encode())
        if not os.path.exists(path) or open(path, "rb").read() != buf.getvalue():
            open(path, "wb").write(buf.getvalue())
    cov_path = os.path.join(out_dir, "coverage.json")
    if full_history and os.path.exists(cov_path):
        import json
        cov = json.load(open(cov_path))
        for sym, info in full_history.items():
            cov["tickers"][sym] = {"status": "free_source", **info, "note": "not in MarketParquet; free-chain prices, labelled free_source in the daily files"}
        json.dump(cov, open(cov_path, "w"), indent=1, sort_keys=True)
    for line in report:
        print(line)
    newest = top["date"].max() if len(top) else "none"
    print(f"top-up done: {len(added)} tickers topped up, newest session {newest}, cutoff {cutoff}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
