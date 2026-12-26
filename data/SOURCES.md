# Data sources

All read on 26 December 2026 from the [chainladder](https://pypi.org/project/chainladder/) Python package, version 0.10.1
(MPL-2.0), which bundles them. `python/prepare_data.py` rebuilds every file here. I did not download from the CAS website itself.

| File | What it is | Original source |
|---|---|---|
| `schedule_p_1998_2007.csv` | Net paid losses and earned premium ($000) for accident years 1998 to 2007, each followed for 10 years, by insurer group and line. Package file `clrd2025.csv`. | Casualty Actuarial Society loss reserving database, from insurers' NAIC Schedule P filings |
| `raa.csv` | Reinsurance Association of America general liability triangle | Used in Mack (1994) |
| `genins.csv` | General insurance triangle | Taylor and Ashe (1983), used in Mack (1993) |

## Which insurers are kept
Selection uses only what was visible at the end of 2007, plus having a full record. Counts are in `results/data_selection.csv`.

| Step | Triangles left |
|---|---|
| Everything in the file | 772 |
| All 100 cells present | 665 |
| At least $1 million of net premium every year | 228 |
| Positive cumulative paid loss in every cell visible in 2007 | 210 |
