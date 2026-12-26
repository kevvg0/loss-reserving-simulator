"""The Python and R versions share no code. Exact methods must agree to rounding,
random ones to within simulation noise. Run both analyses first."""
import numpy as np
import pandas as pd
import pytest

from reserving.simulator import ROOT

RES = ROOT / "results"


def test_textbook_triangles():
    p, r = pd.read_csv(RES / "examples.csv"), pd.read_csv(RES / "r_examples.csv")
    for col, tol in (("reserve", 1e-9), ("mack_se", 1e-9), ("boot_mean", 0.02), ("boot_sd", 0.04)):
        assert r[col].values == pytest.approx(p[col].values, rel=tol), col


def test_every_real_triangle():
    p, r = pd.read_csv(RES / "schedule_p_backtest.csv"), pd.read_csv(RES / "r_schedule_p.csv")
    d = p.merge(r, on=["lob", "company"], suffixes=("_py", "_r"), validate="one_to_one")
    assert len(d) == len(p) == len(r)
    for a, b in (("chain_ladder", "cl"), ("mack_se_py", "mack_se_r"), ("bf_py", "bf_r"), ("actual_py", "actual_r")):
        assert d[b].values == pytest.approx(d[a].values, rel=1e-9), a


def test_simulated_coverage():
    p = pd.read_csv(RES / "simulation_coverage.csv").set_index("scenario")
    r = pd.read_csv(RES / "r_simulation.csv").set_index("scenario").loc[p.index]
    for a, b in (("mack_inside", "mack_coverage"), ("boot_inside", "bootstrap_coverage")):
        noise = np.sqrt(p[a] * (1 - p[a]) * (1 / p.n + 1 / r.sims))
        assert ((p[a] - r[b]).abs() < 4 * noise).all(), (p[a] - r[b]) / noise
