"""Read-only: try Yahoo symbols for the MSCI Emerging Markets future around the 2026-11-09..13 hole."""
import yfinance as yf

out = ["ticker,date,open,high,low,close,volume"]
for t in ("ES=F", "ALI=F", "MME=F", "MMEZ26.NYB", "MMEZ26.NYM", "MMEZ26.CME", "MMEH27.NYB", "MME=F.NYB", "MFS=F", "EMD=F"):
    try:
        for kw in (dict(start="2026-10-28", end="2026-11-25"), dict(period="3mo")):
            df = yf.Ticker(t).history(auto_adjust=False, **kw)
            df = df[(df.index.strftime("%Y-%m-%d") >= "2026-10-28") & (df.index.strftime("%Y-%m-%d") < "2026-11-25")] if len(df) else df
            print(t, kw, len(df))
            if len(df):
                break
    except Exception as exc:
        print(t, "error", exc)
        continue
    for i, r in df.iterrows():
        out.append(f"{t},{i:%Y-%m-%d},{r['Open']},{r['High']},{r['Low']},{r['Close']},{r['Volume']}")
open("futures_data/yahoo_mme_bars.csv", "w").write("\n".join(out) + "\n")
