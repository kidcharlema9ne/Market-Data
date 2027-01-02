# Biggest pair surprises

**Moves on 2026-12-31.** A score of +2 means the first market did better than usual, given the second market's move, by twice its typical miss. -2 means worse by the same amount.

| Market | Compared with | Score | It moved | Other moved | Usual for that |
|---|---|---|---|---|---|
| Copper | South African rand | +8.3 | +10.06% | -0.27% | -0.56% |
| Copper | Aluminum | +8.2 | +10.06% | -0.90% | -0.72% |
| Copper | Emerging market stocks | +7.8 | +10.06% | +0.03% | -0.11% |
| Copper | Silver | +7.1 | +10.06% | +5.34% | +2.25% |
| Copper | Gold | +7.1 | +10.06% | +1.79% | +1.07% |
| Copper | Platinum | +5.9 | +10.06% | +6.34% | +3.05% |
| Platinum | South African rand | +4.2 | +6.34% | -0.27% | -0.74% |
| 5-year note | Emerging market stocks | -3.8 | -0.64% | +0.03% | +0.01% |
| 2-year note | Emerging market stocks | -3.7 | -0.27% | +0.03% | -0.00% |
| 2-year note | Nasdaq 100 | -3.7 | -0.27% | -1.17% | +0.03% |
| Silver | South African rand | +3.2 | +5.34% | -0.27% | -1.16% |
| Platinum | Gold | +3.1 | +6.34% | +1.79% | +2.02% |
| 5-year note | 1-month SOFR | -3.0 | -0.64% | -0.02% | -0.13% |
| 5-year note | Japanese yen | -3.0 | -0.64% | -0.33% | -0.12% |
| 3-month SOFR | Emerging market stocks | -2.9 | -0.05% | +0.03% | -0.00% |

Every qualifying pair (188 rows, both directions) is in `surprise_pairs.csv`. All of platinum: `grep '^PL,' surprise_pairs.csv`. A pair that is missing did not qualify (63-day correlation under 0.6 or over 0.98, or no price for both that day).
