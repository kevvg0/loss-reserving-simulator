"""Run everything and write results/ and figures/:  uv run python python/run_analysis.py"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from reserving.data import load_example, load_schedule_p
from reserving.methods import bornhuetter_ferguson, lognormal_quantile, mack, odp_bootstrap
from reserving.simulator import ROOT, load_config, scenario_params, simulate, true_reserve

BLUE, ORANGE, TEXT, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
RES, FIG = ROOT / "results", ROOT / "figures"
Z90 = 1.6448536269514722
N_SIMS, N_BOOT = 2000, 1000
LINES = {"comauto": "Commercial auto", "medmal": "Medical malpractice", "othliab": "Other liability",
         "ppauto": "Personal auto", "prodliab": "Product liability", "wkcomp": "Workers' comp"}
plt.rcParams.update({"font.size": 10, "text.color": TEXT, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": TEXT, "savefig.dpi": 200})


def boot_quantiles(args):
    tri, seed = args
    b = odp_bootstrap(tri, N_BOOT, seed)
    return (*np.quantile(b["total"], [0.05, 0.95]), b["dropped"] / N_BOOT)


def ranges(full, pool, seed):
    """Point estimates, 90% ranges and the truth for a stack of full squares."""
    m = mack(full)
    q = np.array(list(pool.map(boot_quantiles, [(t, [seed, i]) for i, t in enumerate(full)], chunksize=25)))
    return pd.DataFrame({"actual": true_reserve(full), "chain_ladder": m["total_reserve"], "mack_se": m["total_se"],
                         "mack_low": lognormal_quantile(m["total_reserve"], m["total_se"], -Z90),
                         "mack_high": lognormal_quantile(m["total_reserve"], m["total_se"], Z90),
                         "boot_low": q[:, 0], "boot_high": q[:, 1], "boot_dropped": q[:, 2]})


def coverage(d) -> dict:
    out = {"n": len(d), "total_reserve_vs_actual": d.chain_ladder.sum() / d.actual.sum() - 1}
    for k in ("mack", "boot"):
        out |= {f"{k}_inside": d.actual.between(d[f"{k}_low"], d[f"{k}_high"]).mean(),
                f"{k}_actual_above": (d.actual > d[f"{k}_high"]).mean(),
                f"{k}_actual_below": (d.actual < d[f"{k}_low"]).mean()}
    p = out["mack_inside"]
    out["mack_inside_se"] = np.sqrt(p * (1 - p) / len(d))
    return out


# ---- charts ----
def clean(ax):
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(length=0)
    ax.set_axisbelow(True)


def chart_coverage(sim, back, compact=False):
    rows = [(r.label, r.mack_inside) for r in sim.itertuples()] + [("210 real insurer triangles, 1998-2007", back.loc["All", "mack_inside"])]
    fig, ax = plt.subplots(figsize=(8, 2.6 if compact else 3.8))
    y = np.arange(len(rows))[::-1]
    ax.barh(y, [v * 100 for _, v in rows], color=[BLUE] * len(sim) + [ORANGE], height=0.62)
    for yy, (_, v) in zip(y, rows):
        ax.text(v * 100 - 1.2, yy, f"{v:.0%}", va="center", ha="right", color="white", weight="bold")
    ax.axvline(90, color=TEXT, lw=1.2, ls="--")
    ax.text(90.8, len(rows) - 0.75, "90% promised", va="center", fontsize=8.5)
    ax.set_yticks(y, [n for n, _ in rows])
    ax.set_xlim(0, 106)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    clean(ax)
    if not compact:
        fig.suptitle("A '90% range' holds the truth far less than 90% of the time", x=0.01, ha="left", weight="bold", fontsize=12)
        fig.text(0.01, 0.015, "Share of cases where the actual cost fell inside Mack's 90% range. Blue: 2,000 simulated triangles each. Orange: real outcomes.",
                 color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0 if compact else 0.03, 1, 1))
    fig.savefig(FIG / f"coverage{'_compact' if compact else ''}.png")
    plt.close(fig)


def chart_backtest(b):
    big = [k for k, n in b.lob.value_counts().items() if n >= 20]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    rng = np.random.default_rng(0)
    order = sorted(big, key=lambda k: (b[b.lob == k].actual / b[b.lob == k].chain_ladder).median())
    for y, k in enumerate(order):
        d = b[b.lob == k]
        r = (d.actual / d.chain_ladder - 1) * 100
        inside = d.actual.between(d.mack_low, d.mack_high)
        yy = y + rng.uniform(-0.24, 0.24, len(d))
        for mask, c in ((inside, BLUE), (~inside, ORANGE)):
            ax.scatter(r[mask].clip(-100, 200), yy[mask], s=16, color=c, alpha=0.75, lw=0)
        ax.plot([r.median()] * 2, [y - 0.34, y + 0.34], color=TEXT, lw=2)
    ax.axvline(0, color=MUTED, lw=1)
    ax.grid(axis="x", color=GRID)
    ax.set_yticks(range(len(order)), [f"{LINES[k]} ({(b.lob == k).sum()})" for k in order])
    ax.set_xticks([-100, -50, 0, 50, 100, 150, 200], ["-100%", "-50%", "0", "+50%", "+100%", "+150%", "+200%\nor more"])
    ax.set_xlabel("Actual cost compared with the chain ladder reserve")
    clean(ax)
    fig.suptitle("Chain ladder ran high for personal auto; other liability had the worst surprises", x=0.01, ha="left", weight="bold", fontsize=12)
    fig.text(0.01, 0.015, "One dot per insurer. Blue: inside Mack's 90% range. Orange: outside. Black bar: median.", color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(FIG / "backtest_by_line.png")
    plt.close(fig)


def main() -> int:
    RES.mkdir(exist_ok=True), FIG.mkdir(exist_ok=True)
    cfg = load_config()
    ex = []
    for name in ("raa", "genins"):
        tri = load_example(name)
        m, b = mack(tri), odp_bootstrap(tri, 20000, 1)
        ex.append({"triangle": name, "reserve": m["total_reserve"], "mack_se": m["total_se"],
                   "boot_mean": b["total"].mean(), "boot_sd": b["total"].std(ddof=1)})
    pd.DataFrame(ex).to_csv(RES / "examples.csv", index=False)

    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        sims = []
        for s, name in enumerate(cfg["scenarios"]):
            d = ranges(simulate(scenario_params(cfg, name), N_SIMS, [2027, s]), pool, 100 + s)
            sims.append({"scenario": name, "label": cfg["scenarios"][name]["label"]} | coverage(d))
        keys, paid, prem = load_schedule_p()
        b = pd.concat([keys, ranges(paid, pool, 999)], axis=1)
    sims = pd.DataFrame(sims)
    b["bf"] = bornhuetter_ferguson(paid, prem)["reserve"].sum(-1)
    b.to_csv(RES / "schedule_p_backtest.csv", index=False)
    sims.to_csv(RES / "simulation_coverage.csv", index=False)

    def line_stats(d):
        e_cl, e_bf = (d.chain_ladder / d.actual - 1), (d.bf / d.actual - 1)
        ok = d.actual > 0
        return coverage(d) | {"bf_total_vs_actual": d.bf.sum() / d.actual.sum() - 1,
                              "cl_median_abs_error": e_cl[ok].abs().median(), "bf_median_abs_error": e_bf[ok].abs().median(),
                              "median_actual_vs_cl": (d.actual / d.chain_ladder - 1).median(),
                              "cl_closer_share": ((d.chain_ladder - d.actual).abs() < (d.bf - d.actual).abs()).mean()}
    back = pd.DataFrame({"All": line_stats(b)} | {k: line_stats(g) for k, g in b.groupby("lob")}).T
    back.to_csv(RES / "backtest_by_line.csv", index_label="line")
    chart_coverage(sims, back), chart_coverage(sims, back, True), chart_backtest(b)
    (RES / "summary.json").write_text(json.dumps({"examples": ex, "simulation": sims.to_dict("records"),
                                                  "backtest": back.to_dict("index")}, indent=1))
    pd.set_option("display.width", 220, "display.max_columns", 30)
    print(pd.DataFrame(ex), sims.drop(columns="label").round(3).T, back.astype(float).round(3).T, b.boot_dropped.describe(), (b.actual <= 0).sum(), sep="\n\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
