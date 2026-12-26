"""Load the triangles in data/ as arrays."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .simulator import ROOT


def load_example(name: str) -> np.ndarray:
    """Textbook triangles: 'raa' or 'genins'. Cells below the diagonal are NaN."""
    return pd.read_csv(ROOT / "data" / f"{name}.csv", index_col=0).values.astype(float)


def load_schedule_p():
    """Returns (keys, cumulative paid (companies, 10, 10) with real outcomes, premium (companies, 10))."""
    d = pd.read_csv(ROOT / "data" / "schedule_p_1998_2007.csv")
    keys = d[["lob", "company"]].drop_duplicates().reset_index(drop=True)
    d = d.sort_values(["lob", "company", "accident_year", "lag"])
    keys = keys.sort_values(["lob", "company"]).reset_index(drop=True)
    paid = d["paid"].to_numpy(float).reshape(len(keys), 10, 10)
    prem = d["premium"].to_numpy(float).reshape(len(keys), 10, 10)[:, :, 0]
    return keys, paid, prem
