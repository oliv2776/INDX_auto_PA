import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "klipper_extras"))

import indx_eddy_check as ec  # noqa: E402


def _steps(fn, start=0.3, noise=0.0, seed=1):
    rnd = random.Random(seed)
    out = []
    for i in range(101):
        z = start + i * 0.04
        out.append((z, [fn(z) + rnd.gauss(0, noise) for _ in range(12)]))
    return out


def good(z):
    # closer = higher frequency, flattening with distance
    return 3.0e6 + 4.0e4 / (z + 0.8)


def test_clean_signal_passes():
    res = ec.analyse(_steps(good))
    assert not res["bad"] and not res["missing"]
    assert "augmente à chaque pas" in ec.verdict(res, 0.3)


def test_touching_nozzle_is_at_the_bottom():
    res = ec.analyse(_steps(lambda z: good(max(z, 0.45))))
    assert res["bad"] and all(r["z"] < 0.8 for r in res["bad"])
    assert "touche" in ec.verdict(res, 0.3)


def test_weak_far_signal_is_at_the_top():
    # far from the bed the step change falls under the noise
    res = ec.analyse(_steps(lambda z: 3.0e6 + 4.0e4 / (z + 0.8) ** 4, noise=40.0))
    assert res["bad"] and all(r["z"] > 1.8 for r in res["bad"])
    assert "trop faible" in ec.verdict(res, 0.3)


def test_noisy_everywhere():
    res = ec.analyse(_steps(good, noise=3000.0, seed=3))
    assert len(res["bad"]) > 10
    assert "bruitée partout" in ec.verdict(res, 0.3)


def test_missing_data():
    steps = _steps(good)
    steps[50] = (steps[50][0], [])
    res = ec.analyse(steps)
    assert res["missing"]
    assert "sans mesure" in ec.verdict(res, 0.3)


def test_one_off_jump_is_not_a_weak_signal():
    # strong signal, but the reading jumps for two steps (as on the printer)
    def f(z):
        base = good(z)
        return base + (1500.0 if 3.77 < z < 3.83 else 0.0)
    res = ec.analyse(_steps(f, noise=12.0))
    assert res["bad"] and all(3.7 < r["z"] < 3.9 for r in res["bad"])
    v = ec.verdict(res, 0.3)
    assert "perturbation passagère" in v and "trop faible" not in v
