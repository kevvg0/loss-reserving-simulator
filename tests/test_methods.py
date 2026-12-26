import warnings

import numpy as np
import pytest

from reserving.data import load_example, load_schedule_p
from reserving.methods import bornhuetter_ferguson, chain_ladder, lognormal_quantile, mack, odp_bootstrap
from reserving.simulator import load_config, scenario_params, simulate, true_reserve

TINY = np.array([[100.0, 150, 165], [110, 170, np.nan], [120, np.nan, np.nan]])


def test_chain_ladder_worked_by_hand():
    # f1 = (150 + 170) / (100 + 110) = 1.523810 ; f2 = 165 / 150 = 1.1
    r = chain_ladder(TINY)
    assert r["factors"] == pytest.approx([320 / 210, 1.1])
    assert r["ultimate"] == pytest.approx([165, 187, 120 * 320 / 210 * 1.1])
    assert r["reserve"].sum() == pytest.approx(17 + 120 * (320 / 210 * 1.1 - 1))


@pytest.mark.parametrize("name,reserve,se", [("raa", 52135, 26909), ("genins", 18680856, 2447095)])
def test_mack_matches_published_results(name, reserve, se):
    m = mack(load_example(name))
    assert round(float(m["total_reserve"])) == reserve and round(float(m["total_se"])) == se


@pytest.mark.parametrize("name", ["raa", "genins"])
def test_mack_matches_chainladder_package(name):
    warnings.filterwarnings("ignore")
    import chainladder as cl
    r = cl.MackChainladder().fit(cl.Development(sigma_interpolation="mack").fit_transform(cl.load_sample(name)))
    m = mack(load_example(name))
    assert float(m["total_reserve"]) == pytest.approx(float(r.ibnr_.sum()), rel=1e-9)
    assert float(m["total_se"]) == pytest.approx(float(np.ravel(r.total_mack_std_err_)[-1]), rel=1e-9)


def test_stacked_triangles_give_the_same_answer_as_one_at_a_time():
    _, paid, _ = load_schedule_p()
    together = mack(paid[:20])["total_se"]
    assert together == pytest.approx([mack(p)["total_se"] for p in paid[:20]])


def test_methods_never_look_below_the_diagonal():
    _, paid, prem = load_schedule_p()
    n = 10
    i, j = np.indices((n, n))
    hidden = np.where(i + j <= n - 1, paid[0], 1e12)
    assert mack(hidden)["total_reserve"] == mack(paid[0])["total_reserve"]
    assert mack(hidden)["total_se"] == mack(paid[0])["total_se"]
    assert bornhuetter_ferguson(hidden, prem[0])["reserve"].sum() == bornhuetter_ferguson(paid[0], prem[0])["reserve"].sum()
    assert np.array_equal(odp_bootstrap(hidden, 50, 1)["total"], odp_bootstrap(paid[0], 50, 1)["total"])


def test_bf_equals_chain_ladder_when_the_prior_is_the_chain_ladder_answer():
    c, prem = load_example("genins"), np.full(10, 1e7)
    ult = chain_ladder(c)["ultimate"]
    for i in range(10):
        bf = bornhuetter_ferguson(c, prem, ult[i] / 1e7)
        assert bf["reserve"][i] == pytest.approx(ult[i] - np.nan_to_num(c[i, 9 - i]))


def test_bootstrap_centres_on_the_chain_ladder():
    # England & Verrall report a prediction error near 16% of the reserve for this triangle
    b = odp_bootstrap(load_example("genins"), 20000, 1)["total"]
    assert b.mean() == pytest.approx(18680856, rel=0.02)
    assert b.std() / b.mean() == pytest.approx(0.16, abs=0.01)


def test_lognormal_quantile_recovers_mean_and_se():
    x = lognormal_quantile(100.0, 30.0, np.random.default_rng(0).standard_normal(400_000))
    assert x.mean() == pytest.approx(100, rel=0.01) and x.std() == pytest.approx(30, rel=0.02)


def test_simulator_mean_matches_theory():
    p = scenario_params(load_config(), "stable")
    full = simulate(p | {"inflation": 0.0, "future_inflation": 0.0}, 2000, 1)
    expected = 400 * 1.03 ** np.arange(10) * 10000
    assert full[:, :, -1].mean(0) == pytest.approx(expected, rel=0.02)
    assert (np.diff(full, axis=-1) >= 0).all()


def test_scenarios_push_the_chain_ladder_the_right_way():
    cfg = load_config()
    def bias(s):
        f = simulate(scenario_params(cfg, s), 1000, 1)
        return mack(f)["total_reserve"].mean() / true_reserve(f).mean() - 1
    assert abs(bias("stable")) < 0.03
    assert bias("speed_up") > 0.1 and bias("slow_down") < -0.1 and bias("inflation") < -0.1
