"""Write the files in data/ from the CAS data bundled with the chainladder package:
uv run python python/prepare_data.py"""
from __future__ import annotations

from importlib.resources import files

import numpy as np
import pandas as pd

from reserving.simulator import ROOT

SRC = files("chainladder") / "utils" / "data"


def main():
    for name in ("raa", "genins"):
        d = pd.read_csv(SRC / f"{name}.csv")
        d["lag"] = d["development"] - d["origin"] + 1
        d.pivot(index="origin", columns="lag", values="values").to_csv(ROOT / "data" / f"{name}.csv")

    d = pd.read_csv(SRC / "clrd2025.csv").rename(columns={
        "GRCODE": "company", "AccidentYear": "accident_year", "DevelopmentLag": "lag", "CumPaidLoss": "paid",
        "EarnedPremNet": "premium", "LOB": "lob"})[["lob", "company", "accident_year", "lag", "paid", "premium"]]
    steps = [("companies in the file", d.groupby(["lob", "company"]).ngroups)]
    key = ["lob", "company"]
    g = d.groupby(key)
    d = d[g["lag"].transform("size") == 100]
    steps.append(("all 100 cells present, 1998-2007 by 10 lags", d.groupby(key).ngroups))
    assert not d.duplicated(key + ["accident_year", "lag"]).any()
    d = d[d.groupby(key)["premium"].transform("min") >= 1000]
    steps.append(("at least $1 million net premium every year", d.groupby(key).ngroups))
    # Only what was visible at the end of 2007 decides who is kept, so the later outcome cannot bias the choice.
    seen = d["accident_year"] + d["lag"] - 1 <= 2007
    bad = d[seen & (d["paid"] <= 0)][key].drop_duplicates()
    d = d.merge(bad.assign(bad=1), on=key, how="left")
    d = d[d["bad"].isna()].drop(columns="bad")
    steps.append(("positive cumulative paid in every cell visible in 2007", d.groupby(key).ngroups))
    d.sort_values(key + ["accident_year", "lag"]).to_csv(ROOT / "data" / "schedule_p_1998_2007.csv", index=False)
    audit = pd.DataFrame(steps, columns=["step", "triangles_left"])
    audit.to_csv(ROOT / "results" / "data_selection.csv", index=False)
    print(audit.to_string(index=False))
    print(d.groupby("lob")["company"].nunique())
    assert np.isfinite(d["paid"]).all()


if __name__ == "__main__":
    main()
