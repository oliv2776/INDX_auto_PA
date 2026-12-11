import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "klipper_extras"))

from sim import simulate  # noqa: E402
from indx_auto_pa import analysis as an  # noqa: E402


def _run(**kw):
    t, f, plans = simulate(**kw)
    return an.analyse_sweep(t, f, plans, slow_v=0.8, fast_v=8.0,
                            slow_half_s=kw.get("tslow", 1.0),
                            fast_half_s=kw.get("tfast", 0.25),
                            smooth_time=kw.get("smooth", 0.04),
                            sensor_delay=kw.get("delay", 0.004))


@pytest.mark.parametrize("k_true", [0.025, 0.035, 0.05])
def test_recommended_k_close_to_truth(k_true):
    res = _run(k_true=k_true)
    assert res.k_opt is not None
    assert abs(res.k_opt - k_true) <= 0.008, (res.k_opt, res.estimates)


def test_inverted_load_cell_is_detected():
    res = _run(k_true=0.035, gain=-120.0)
    assert res.force_sign == -1.0
    res2 = _run(k_true=0.035, gain=120.0)
    assert res2.force_sign == 1.0
    assert abs(res.k_opt - res2.k_opt) < 0.004


def test_fall_signed_area_crosses_zero_near_truth():
    res = _run(k_true=0.035)
    assert res.bd_signed_fall_fit is not None
    assert abs(res.bd_signed_fall_fit.k_opt - 0.035) <= 0.006


def test_k_at_edge_is_reported_not_extrapolated():
    # true K far above the swept range: the median must ignore estimators
    # that fall outside [kmin, kmax]
    res = _run(k_true=0.12, ks=[round(0.005 * i, 4) for i in range(1, 9)])
    if res.k_opt is not None:
        assert res.k_opt <= 0.04 + 1e-9


def test_correlate_matches_direct_sum():
    rng = np.random.default_rng(0)
    f = rng.normal(size=37)
    c = rng.normal(size=23)
    corr, lags = an._correlate_full(f, c)
    direct = np.correlate(f, c, mode="full")
    assert np.allclose(corr, direct)
    assert lags[0] == -(len(c) - 1) and lags[-1] == len(f) - 1


def test_detrend_removes_line():
    x = np.arange(100, dtype=float)
    y = 3.0 * x + 7.0
    assert np.allclose(an.detrend(y), 0.0, atol=1e-9)


@pytest.mark.parametrize("k_true", [0.02, 0.05, 0.07])
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_noisy_sweeps_all_estimators(k_true, seed):
    res = _run(k_true=k_true, seed=seed, noise=8.0,
               ks=[round(0.005 * i, 4) for i in range(1, 19)])
    assert abs(res.k_opt - k_true) <= 0.006, (res.k_opt, res.estimates)
    # four of the five estimators within 0.008 of the truth
    good = [v for v in res.estimates.values()
            if v is not None and abs(v - k_true) <= 0.008]
    assert len(good) >= 4, res.estimates


def test_uncompensated_delay_biases_high():
    t, f, plans = simulate(k_true=0.035, delay=0.004)
    res = an.analyse_sweep(t, f, plans, 0.8, 8.0, 1.0, 0.25, smooth_time=0.04,
                           sensor_delay=0.0)
    res_c = an.analyse_sweep(t, f, plans, 0.8, 8.0, 1.0, 0.25, smooth_time=0.04,
                             sensor_delay=0.004)
    assert res.k_opt > res_c.k_opt
