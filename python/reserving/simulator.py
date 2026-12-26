"""Claims simulator: makes loss triangles where the true final cost is known.

Each claim occurs in an accident year, waits, and is paid once. The size of a claim is lognormal
and grows with inflation up to the year it is paid.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]


def load_config() -> dict:
    return json.loads((ROOT / "config" / "simulator.json").read_text())


def scenario_params(cfg: dict, name: str) -> dict:
    p = {k: v for k, v in cfg.items() if k != "scenarios"}
    return p | {"settle_factor": 1.0, "settle_from": 1, "future_inflation": p["inflation"]} | cfg["scenarios"][name]


def simulate(p: dict, n_sims: int, rng=None) -> np.ndarray:
    """Full cumulative squares (n_sims, n, n). The upper triangle is what the actuary sees;
    the rest is what really happens afterwards."""
    rng = np.random.default_rng(rng)
    n = p["n_years"]
    base = np.array(p["settlement_rate"], dtype=float)
    s2 = np.log1p(p["severity_cv"] ** 2)
    mu = np.log(p["mean_severity"]) - s2 / 2
    left = rng.poisson(p["claims_per_year"] * (1 + p["growth"]) ** np.arange(n), size=(n_sims, n))
    paid = np.zeros((n_sims, n, n))
    for j in range(n):
        cal = np.arange(n) + j + 1                                   # calendar year; the reserve date is year n
        # a change in settlement speed lasts from settle_from up to the reserve date and beyond
        rate = np.where(cal >= p["settle_from"], np.minimum(base[j] * p["settle_factor"], 1.0), base[j])
        rate = np.ones(n) if j == n - 1 else rate
        count = rng.binomial(left, rate)
        left = left - count
        index = (1 + p["inflation"]) ** np.minimum(cal - 1, n - 1) * (1 + p["future_inflation"]) ** np.maximum(cal - n, 0)
        size = np.exp(mu + np.sqrt(s2) * rng.standard_normal(count.sum()))
        owner = np.repeat(np.arange(count.size), count.ravel())
        paid[:, :, j] = np.bincount(owner, size, count.size).reshape(count.shape) * index
    return np.cumsum(paid, axis=-1)


def true_reserve(full: np.ndarray) -> np.ndarray:
    n = full.shape[-1]
    return (full[..., -1] - full[..., np.arange(n), n - 1 - np.arange(n)]).sum(-1)
