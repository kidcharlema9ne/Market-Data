# Market Data operating instructions

[Michael's GitHub master index](https://github.com/kidcharlema9ne/Master-Index) locates projects by nickname, including the live Gmail sender, timers and reports.

**Futures data.** For ANY futures task ("find my futures"), read [FUTURES_DATA.md](FUTURES_DATA.md) first: where the daily futures prices live (Cloudflare R2, readable only through GitHub Actions secrets in this repo), how to fetch them, and the standing rules for futures work.

**Scope.** This repo holds market data and the alert senders only. The insider buying research study (code, decision log, shared log, findings) moved to `kidcharlema9ne/insider-scanner` on 22 Nov 2026; look there for anything about insider buying, Form 4 or SEC research.

**Correlations / daily recaps.** Futures correlations are already calculated in [correlations/](correlations/README.md) (1-month, 3-month, 1-year: 21, 63 and 252 trading days). Look them up there; do not recalculate.
