# Biggest pair surprises

**Moves on 2026-12-30.** A score of +2 means the first market did better than usual, given the second market's move, by twice its typical miss. -2 means worse by the same amount.

| Market | Compared with | Score | It moved | Other moved | Usual for that |
|---|---|---|---|---|---|
| Brent crude (ICE) | Gasoline | -2.5 | -3.28% | -0.76% | -0.49% |
| Brent crude (NYMEX) | Gasoline | -2.5 | -3.28% | -0.76% | -0.49% |
| WTI crude | Gasoline | -2.2 | -3.26% | -0.76% | -0.60% |
| Russell 2000 | VIX | -1.7 | -1.53% | +2.34% | -0.37% |
| Copper | Silver | +1.7 | +0.81% | -2.18% | -1.01% |
| Ultra bond | Ultra 10-year | -1.6 | -0.21% | +0.07% | +0.12% |
| Ultra bond | 10-year note | -1.6 | -0.21% | +0.10% | +0.20% |
| Ether | S&P 500 | +1.5 | +1.66% | -0.85% | -2.14% |
| Russell 2000 | Emerging market stocks | -1.5 | -1.53% | -0.71% | -0.32% |
| Russell 2000 | Nasdaq 100 | -1.5 | -1.53% | -0.72% | -0.38% |
| Copper | Platinum | +1.4 | +0.81% | -1.33% | -0.84% |
| Heating oil | Gasoline | -1.4 | -3.02% | -0.76% | -0.88% |
| Ultra bond | 5-year note | -1.3 | -0.21% | +0.10% | +0.26% |
| Copper | South African rand | +1.3 | +0.81% | -0.45% | -0.83% |
| Soybean meal | Soybeans | +1.2 | +1.36% | +0.04% | -0.01% |

Every qualifying pair (164 rows, both directions) is in `surprise_pairs.csv`. All of platinum: `grep '^PL,' surprise_pairs.csv`. A pair that is missing did not qualify (63-day correlation under 0.6 or over 0.98, or no price for both that day).
