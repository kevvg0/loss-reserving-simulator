# Loss reserving and chain ladder simulator (Python and R)

**Question.** When an actuary puts a 90% range around a loss reserve, how often does the real cost land inside it?

**Answer.** For 210 real US insurer triangles, **71% of the time**. Set at the end of 2007 and checked against what was paid by
2016, the reserves were within 1% in total, but the typical single reserve missed by 18%. One-page write-up: [report.pdf](report.pdf).

![Coverage](figures/coverage.png)

## What is in it
| | Python | R |
|---|---|---|
| Chain ladder, Mack standard errors, Bornhuetter-Ferguson (Cape Cod), bootstrap | `python/reserving/methods.py` | `R/reserving.R` |
| Claims simulator with five scenarios | `python/reserving/simulator.py` | `R/reserving.R` |
| Full analysis | `python/run_analysis.py` | `R/run_analysis.R` |
| Tests | `tests/*.py` | `tests/test_reserving.R` |
| Interactive app, with upload for your own triangle | `app.py` | |

The two versions were written separately and share only the settings file and data. They agree to rounding on all 210 real
triangles, and within simulation noise on everything random (`tests/test_python_vs_r.py`).

## Results
**Simulated insurers** (2,000 per row, true answer known; Python)

| Scenario | Average reserve error | Mack 90% range held | Bootstrap 90% range held |
|---|---|---|---|
| Stable: nothing changes | +1% | 84% | 87% |
| Rare huge claims | +1% | 82% | 81% |
| Claims paid 15% faster in last 3 years | +29% | 42% | 43% |
| Claims paid 15% slower in last 3 years | −24% | 32% | 37% |
| Inflation jumps to 10% after reserve date | −17% | 53% | 57% |

**Real insurers** (reserves at end of 2007 against payments over ten years)

| Line | Triangles | Total reserve error | Typical miss | Mack 90% range held | Cost above range | Cost below range |
|---|---|---|---|---|---|---|
| **All** | 210 | −1% | 18% | 71% | 15% | 14% |
| Personal auto | 80 | +1% | 16% | 70% | 4% | 26% |
| Commercial auto | 53 | −9% | 16% | 81% | 15% | 4% |
| Other liability | 46 | +9% | 31% | 67% | 28% | 4% |
| Workers' comp | 23 | −8% | 17% | 65% | 22% | 13% |
| Medical malpractice | 4 | −36% | 37% | 50% | 50% | 0% |
| Product liability | 4 | +17% | 15% | 75% | 0% | 25% |

Above and below should each be about 5%. Medical malpractice and product liability have only four triangles each, too few to judge.

![By line](figures/backtest_by_line.png)

## Method
1. **Chain ladder:** volume-weighted development factors, no tail factor.
2. **Mack (1993):** standard error of the total reserve; the 90% range assumes a lognormal shape.
3. **Bootstrap (England and Verrall):** over-dispersed Poisson residuals, resampled, with gamma process variance.
4. **Bornhuetter-Ferguson:** expected loss ratio taken from the triangle itself (Cape Cod).
5. **Simulator:** Poisson claim counts, lognormal claim sizes, a settlement rate for each development year, and inflation by payment
   year. Speed-up and slow-down scale the settlement rate by 15% from calendar year 8 on.
6. **Checks:** a hand calculation; the published Mack results for RAA (52,135; 26,909) and GenIns (18,680,856; 2,447,095);
   and the `chainladder` package.

All simulator settings in `config/simulator.json` are my choices, not fitted to a company.

## Limitations
- One period. The 2008 recession hit many insurers at once, so these are not 210 independent tests.
- Only insurers with complete records to 2016 are included, so ones that failed or merged may be missing.
- Paid losses only. No case estimates, claim counts or judgment.
- "Actual" means paid within ten years. Later payments are not counted.
- The simulator pays each claim once and has no reopened claims, recoveries or reinsurance.

## Run it
```bash
uv sync
uv run python python/run_analysis.py
Rscript R/run_analysis.R
uv run pytest
Rscript tests/test_reserving.R
uv run streamlit run app.py
```
R needs `jsonlite`, `ggplot2` and `testthat`. `python/build_report.py` makes the PDF and needs Node with Playwright.
