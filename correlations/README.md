# Futures correlation tables

**Prices through 2026-12-30.** Look numbers up here; do not recalculate them.

- `pairs.csv`: one row per pair with the 1-month, 3-month and 1-year figures. All of ZN: `grep '^ZN,' pairs.csv`
- `BY_MARKET.md`: for each market, the five it moves with most and the five it moves against most.
- `matrix_1m.csv`, `matrix_3m.csv`, `matrix_1y.csv`: the full square grids.

Method: correlation of daily close-to-close percent changes; 1 month = 21 trading days, 3 months = 63, 1 year = 252. Blank = not enough data.
Bonds are price changes, so a positive number with ZN means moving with bond prices (opposite to yields).
Currency futures are quoted in dollars per unit, so 6J up means the yen is stronger.
Micros use the full-size market: MES=ES, MNQ=NQ, M2K=RTY, MYM=YM, MBT=BTC, MCL=CL, MHNG=NG, QG=NG, MGC=GC, SIL=SI, MHG=HG.
Stale markets: none.

Daily surprises (one market's move against another's): `SURPRISES.md` and `surprise_pairs.csv`, built by `futures_data/build_pair_surprise.py`.

Built by `futures_data/build_correlations.py`, run by the `recent-prices.yml` job after each price update.
