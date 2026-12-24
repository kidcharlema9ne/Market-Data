"""Read-only: fetch Yahoo MME=F daily bars around the 2026-11-09..13 hole (Michael asked for Yahoo, 24 Dec 2026)."""
import yfinance as yf

df = yf.download("MME=F", start="2026-10-28", end="2026-11-25", auto_adjust=False, progress=False, multi_level_index=False)
df.index = [i.strftime("%Y-%m-%d") for i in df.index]
df[["Open", "High", "Low", "Close", "Volume"]].to_csv("futures_data/yahoo_mme_bars.csv", index_label="date")
print(df.to_string())
