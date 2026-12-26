"""Interactive reserving simulator:  uv run streamlit run app.py"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "python"))
from reserving.data import load_example  # noqa: E402
from reserving.methods import chain_ladder, lognormal_quantile, mack, odp_bootstrap  # noqa: E402
from reserving.simulator import load_config, scenario_params, simulate, true_reserve  # noqa: E402

Z90, cfg = 1.6448536, load_config()
st.set_page_config(page_title="Loss reserving simulator", layout="wide")
st.title("Loss reserving simulator")

with st.sidebar:
    st.header("Triangle")
    source = st.radio("Source", ["Simulate one", "GenIns (textbook)", "RAA (textbook)", "Upload a CSV"])
    p = None
    if source == "Simulate one":
        s = st.selectbox("Start from", list(cfg["scenarios"]), format_func=lambda k: cfg["scenarios"][k]["label"])
        p = scenario_params(cfg, s)
        p["claims_per_year"] = st.slider("Claims a year", 50, 2000, p["claims_per_year"], 50, key=f"n{s}")
        p["severity_cv"] = st.slider("Claim size variability (CV)", 0.5, 8.0, float(p["severity_cv"]), 0.5, key=f"cv{s}")
        p["settle_factor"] = st.slider("Payment speed, last 3 years", 0.6, 1.4, float(p["settle_factor"]), 0.05, key=f"sp{s}",
                                       help="1.0 = no change. Above 1 = claims are paid faster than before.")
        p["settle_from"] = 8
        p["future_inflation"] = st.slider("Inflation after the reserve date, %", 0, 15, round(p["future_inflation"] * 100), key=f"inf{s}") / 100
        seed = st.number_input("Random seed", 1, 9999, 1)
    elif source == "Upload a CSV":
        up = st.file_uploader("Cumulative triangle: first column = accident year, then one column per development year, blanks below the diagonal", "csv")


def span(low, high):
    unit, tag, d = (1e6, "m", 1) if high >= 1e6 else (1e3, "k", 1) if high >= 1e4 else (1, "", 0)
    return f"{low / unit:,.{d}f}\u2013{high / unit:,.{d}f}{tag}"


truth = None
if source == "Simulate one":
    tri = simulate(p, 1, int(seed))[0]
    truth = float(true_reserve(tri))
elif source == "Upload a CSV":
    if up is None:
        st.info("Upload a triangle to begin.")
        st.stop()
    tri = pd.read_csv(up, index_col=0).to_numpy(float)
else:
    tri = load_example(source.split()[0].lower())
n = tri.shape[0]
i, j = np.indices(tri.shape)
if tri.shape[0] != tri.shape[1] or n < 4 or np.isnan(tri[i + j <= n - 1]).any() or (tri[i + j <= n - 1] <= 0).any():
    st.error("The triangle must be square, at least 4 by 4, with a positive number in every cell on or above the diagonal.")
    st.stop()
seen = np.where(i + j <= n - 1, tri, np.nan)

m, b, cl = mack(seen), odp_bootstrap(seen, 5000, 1), chain_ladder(seen)
lo, hi = (float(lognormal_quantile(m["total_reserve"], m["total_se"], z)) for z in (-Z90, Z90))
blo, bhi = np.quantile(b["total"], [0.05, 0.95])
c = st.columns(4)
c[0].metric("Chain ladder reserve", f"{m['total_reserve']:,.0f}")
c[1].metric("Mack 90% range", span(lo, hi))
c[2].metric("Bootstrap 90% range", span(blo, bhi))
if truth is not None:
    c[3].metric("What really happened", f"{truth:,.0f}", "inside Mack's range" if lo <= truth <= hi else "outside Mack's range",
                delta_color="normal" if lo <= truth <= hi else "inverse", delta_arrow="off")

left, right = st.columns([3, 2])
with left:
    st.subheader("Triangle, filled in by the chain ladder")
    show = pd.DataFrame(cl["full"], columns=[f"Yr {k + 1}" for k in range(n)], index=[f"AY {k + 1}" for k in range(n)])
    st.dataframe(show.style.format("{:,.0f}").apply(
        lambda _: pd.DataFrame(np.where(np.isnan(seen), "color:#c2500f;background-color:#fff3e0", ""), show.index, show.columns), axis=None))
    st.caption("Shaded cells are predictions. Development factors: " + ", ".join(f"{f:.3f}" for f in cl["factors"]))
with right:
    st.subheader("Bootstrap reserves")
    unit, axis = (1e6, "Reserve, millions") if m["total_reserve"] >= 1e6 else (1e3, "Reserve, thousands")
    h, e = np.histogram(b["total"], 40)
    st.bar_chart(pd.DataFrame({"Simulations": h}, index=pd.Index([round(v / unit, 2) for v in (e[:-1] + e[1:]) / 2], name=axis)),
                 color="#257de0", x_label=axis, y_label="")

if source == "Simulate one":
    st.subheader("Is the 90% range right 90% of the time?")
    full = simulate(p, 2000, 7)
    mm, t = mack(full), true_reserve(full)
    l2, h2 = (lognormal_quantile(mm["total_reserve"], mm["total_se"], z) for z in (-Z90, Z90))
    inside = float(((t >= l2) & (t <= h2)).mean())
    d = st.columns(3)
    d[0].metric("Truth inside Mack's range", f"{inside:.0%}", help="2,000 fresh triangles with these settings. It should be 90%.")
    d[1].metric("Truth above the range (reserve too low)", f"{float((t > h2).mean()):.0%}")
    d[2].metric("Average reserve error", f"{mm['total_reserve'].mean() / t.mean() - 1:+.1%}")
