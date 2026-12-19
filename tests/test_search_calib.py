"""K search (secant), the exponential estimator, the live force, the
calibration on known K, the re-analysis of saved measurements, Orca's
adaptive pressure advance and the outer wall flow."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "klipper_extras"))

from fake_klippy import FakeConfig, FakeGcmd, FakePrinter  # noqa: E402
import indx_auto_pa  # noqa: E402
from indx_auto_pa import analysis as an  # noqa: E402
from indx_auto_pa import calib as cb  # noqa: E402
import sim  # noqa: E402


def _setup(tmp_path, k_true=0.04, cfg=None, sim_kw=None):
    printer = FakePrinter(str(tmp_path), sim_kw or dict(k_true=k_true, seed=3), 0)
    mod = indx_auto_pa.load_config(FakeConfig(printer, cfg))
    printer.handlers["klippy:ready"]()
    return printer, mod


def _results(tmp_path):
    d = os.path.join(str(tmp_path), "indx_auto_pa")
    out = []
    for f in sorted(os.listdir(d)):
        if f.endswith(".json") and f not in ("profiles.json", "calibration.json"):
            out.append(json.load(open(os.path.join(d, f))))
    return out


def test_secant_next_narrows_the_crossing():
    ks = [0.001] + [round(0.005 * i, 4) for i in range(1, 17)]
    for kt in (0.012, 0.035, 0.07):
        done, seq = {}, []
        while True:
            k, why = an.secant_next(ks, done)
            if k is None:
                break
            done[k] = (kt - k) * 100.0
            seq.append(why)
        assert len(done) <= 8 < len(ks)
        lo = max(k for k in done if done[k] > 0)
        hi = min(k for k in done if done[k] <= 0)
        assert lo <= kt <= hi and hi - lo <= 0.0051
        assert "grid" not in seq


def test_secant_falls_back_to_the_grid():
    ks = [0.01 * i for i in range(1, 8)]
    done = {}
    while True:
        k, why = an.secant_next(ks, done)
        if k is None:
            break
        done[k] = 1.0                     # no sign change: everything
    assert sorted(done) == ks and why == "grid"


def test_exponential_estimator_finds_the_time_constant():
    for kt in (0.02, 0.045):
        t, f, plans = sim.simulate(k_true=kt)[:3]
        r = an.analyse_sweep(t, f, plans, slow_v=0.8, fast_v=8.0, slow_half_s=1.0,
                             fast_half_s=0.25, smooth_time=0.04, sensor_delay=0.004)
        assert r.estimates["exp"] == pytest.approx(kt, abs=0.003)
        assert r.exp_ci[0] <= r.exp_k <= r.exp_ci[1] and r.exp_n >= 30


def test_search_mode_measures_fewer_k(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"TEMP": 220, "FILAMENT": "PLA", "APPLY": 0}))
    sec = _results(tmp_path)[-1]
    assert sec["mode"] == "secant" and sec["search"]["measured"] < sec["search"]["grid"]
    assert sec["k_opt"] == pytest.approx(0.04, abs=0.006)
    assert sec["estimates"]["exp"] == pytest.approx(0.04, abs=0.005)
    assert sec["exp_ci"] and sec["exp_n"] > 10
    out = "\n".join(printer.gcode.responses)
    assert "recherche du K" in out and "valeurs de K mesurées sur" in out
    assert "intervalle à 90 %" in out
    # the live force was kept for the web page
    live = mod.get_status(0)["live"]
    assert live["on"] is False and len(live["t"]) > 100 and live["kind"] == "pa"
    # MODE=GRID: every K
    mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"TEMP": 220, "FILAMENT": "PLA", "APPLY": 0,
                                            "MODE": "GRID"}))
    grid = [r for r in _results(tmp_path) if r["mode"] == "grid"][0]
    assert len(grid["ks"]) == sec["search"]["grid"]


def test_known_k_calibration_and_reanalysis(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"TEMP": 220, "FILAMENT": "PLA", "APPLY": 0}))
    measured = mod.profiles.get("PLA")["pa"]["k"]
    # validated on a print: 20 % higher than measured
    known = round(measured * 1.2, 4)
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "PLA", "KNOWN_K": known}))
    p = mod.profiles.get("PLA")
    assert p["pa"]["k"] == pytest.approx(known) and p["pa"]["source"] == "impression"
    assert p["known_k"]["measured"] == pytest.approx(measured, abs=1e-4)
    assert "il sert au recalage" in printer.gcode.responses[-1]
    st = mod.get_status(0)["calibration"]
    assert st["n"] == 1 and st["enabled"] is False and st["scale"] == pytest.approx(1.2, abs=0.01)
    # enabled: the next measurement is calibrated
    mod.cmd_INDX_AUTO_PA_CALIBRATE(FakeGcmd(printer, {"ENABLE": 1}))
    assert mod.get_status(0)["calibration"]["enabled"] is True
    assert "validé %.4f" % known in printer.gcode.responses[-1]
    mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"TEMP": 220, "FILAMENT": "PLA", "APPLY": 0}))
    last = _results(tmp_path)[-1]
    assert last["k_measured"] is not None
    assert last["k_opt"] == pytest.approx(1.2 * last["k_measured"], rel=0.02)
    assert "recalé sur 1 impression" in last["k_opt_source"]
    # re-analysis of every saved measurement, profiles updated
    first = _results(tmp_path)[0]
    mod.cmd_INDX_AUTO_PA_CALIBRATE(FakeGcmd(printer, {"ENABLE": 0}))
    mod.cmd_INDX_AUTO_PA_REANALYSE(FakeGcmd(printer, {"ALL": 1, "PROFILES": 1}))
    out = printer.gcode.responses[-1]
    assert "2 mesure(s)" in out and first["id"] in out
    again = [r for r in _results(tmp_path) if r["id"] == first["id"]][0]
    assert again["reanalysed"] and again["k_measured"] is None
    assert again["k_opt"] == pytest.approx(first["k_opt"], abs=2e-4)   # float32 capture
    # the profile came from the last measurement: put back to the plain median
    assert mod.profiles.get("PLA")["pa"]["k"] == pytest.approx(last["k_measured"], abs=1e-4)


def test_calibration_model_weights_the_estimators():
    prs = [{"name": "A", "known": 0.040, "measured": 0.030,
            "estimates": {"exp": 0.040, "bd": 0.030, "phase": 0.020}},
           {"name": "B", "known": 0.060, "measured": 0.045,
            "estimates": {"exp": 0.061, "bd": 0.050, "phase": 0.030}},
           {"name": "C", "known": 0.020, "measured": 0.016,
            "estimates": {"exp": 0.020, "bd": 0.012, "phase": 0.012}}]
    m = cb.fit(prs)
    assert m["mode"] == "weighted" and m["n"] == 3
    # exp tracks the prints: it weighs most, and the error drops
    assert max(m["weights"], key=m["weights"].get) == "exp"
    assert m["err_after"] < m["err_before"]
    assert cb.predict(m, {"exp": 0.05, "bd": 0.04, "phase": 0.03}, 0.04) == pytest.approx(0.05, rel=0.05)
    assert cb.fit([]) is None


def test_pa_model_for_orca(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.cmd_INDX_PA_MODEL(FakeGcmd(printer, {"TEMP": 220, "FILAMENT": "PLA", "FLOWS": "6,12,18",
                                             "KEND": 0.08, "CYCLES": 5}))
    pm = mod.profiles.get("PLA")["pa_model"]
    assert [p["flow"] for p in pm["points"]] == [6.0, 12.0, 18.0]
    assert all(p["k"] == pytest.approx(0.04, abs=0.01) for p in pm["points"])
    assert pm["accel"] == 1000.0
    assert len([r for r in _results(tmp_path) if r["kind"] == "pressure_advance"]) == 3
    # the profile's K itself is left alone
    assert "pa" not in mod.profiles.get("PLA")
    assert "pressure advance adaptatif" in printer.gcode.responses[-2]
    assert "chauffe coupée (buse)" in printer.gcode.responses[-1]


def test_outer_wall_flow(tmp_path):
    printer, mod = _setup(tmp_path, sim_kw=dict(flow=True, q_melt=22.0, q_skip=29.0, seed=4))
    mod.cmd_INDX_MAX_FLOW(FakeGcmd(printer, {"TEMP": 220, "FILAMENT": "PLA", "MAX": 30}))
    f = mod.profiles.get("PLA")["flow"]
    assert f.get("external") is not None and f["external"] <= f["max_flow"]
    st = mod.get_status(0)["last_flow"]
    assert st["external"] == f["external"] and st["early_flow"] <= st["limit_flow"]
