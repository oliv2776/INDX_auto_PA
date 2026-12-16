import json
import math
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "klipper_extras"))

from fake_klippy import CmdError, FakeConfig, FakeGcmd, FakePrinter  # noqa: E402
from sim import simulate_flow  # noqa: E402
import indx_auto_pa  # noqa: E402
from indx_auto_pa import flow as fl  # noqa: E402

AREA = math.pi * 0.875 ** 2


def _sweep(qmin=5.0, qmax=35.0, step=1.5, dwell=2.0, warmup=3.0, **kw):
    """Same timeline as INDX_MAX_FLOW: warm-up, 1.5 s hold, levels."""
    flows = [round(qmin + i * step, 3) for i in range(int(round((qmax - qmin) / step)) + 1)]
    t = 0.5
    legs = [(t, t + warmup, flows[0] / AREA)]
    t += warmup + 1.5
    tare = (t - 1.2, t - 0.2)
    levels = []
    for q in flows:
        legs.append((t, t + dwell, q / AREA))
        levels.append(fl.FlowLevel(flow=q, feed=q / AREA, t_start=t, t_end=t + dwell))
        t += dwell
    ts, force = simulate_flow(legs, t + 0.3, AREA, **kw)
    return ts, force, levels, tare


@pytest.mark.parametrize("q_melt,seed", [(15.0, 1), (22.0, 2), (26.0, 3)])
def test_limit_found_near_melt_limit(q_melt, seed):
    ts, force, levels, tare = _sweep(q_melt=q_melt, q_skip=q_melt + 7, seed=seed)
    res = fl.analyse_flow(ts, force, levels, tare, sensor_delay=0.003)
    assert res.force_sign < 0
    assert res.limit_flow is not None and not res.above_range
    assert q_melt - 1.5 <= res.limit_flow <= q_melt + 4.5, (res.limit_flow, res.notes)
    assert res.recommended_max_flow == pytest.approx(round(res.limit_flow * 0.85, 1))
    assert res.collapse_flow is not None and res.collapse_flow > res.limit_flow


def test_no_breakdown_reports_above_range():
    ts, force, levels, tare = _sweep(qmax=20.0, q_melt=40.0, q_skip=50.0)
    res = fl.analyse_flow(ts, force, levels, tare)
    assert res.above_range
    assert res.limit_flow is None
    assert res.recommended_max_flow == pytest.approx(levels[-1].flow)


def test_heater_marker():
    ts, force, levels, tare = _sweep(q_melt=40.0, q_skip=50.0)
    ht = np.arange(0.0, ts[-1], 0.1)
    # the nozzle sags past 18 mm3/s
    q_at = np.zeros_like(ht)
    for lv in levels:
        q_at[(ht >= lv.t_start) & (ht < lv.t_end)] = lv.flow
    temp = 220.0 - np.maximum(q_at - 18.0, 0.0) * 1.5
    power = np.clip(0.3 + q_at * 0.03, 0, 1)
    res = fl.analyse_flow(ts, force, levels, tare, heater_t=ht, heater_temp=temp,
                          heater_target=np.full_like(ht, 220.0), heater_power=power)
    assert res.heater_flow is not None and 18.0 <= res.heater_flow <= 23.0
    assert res.limit_flow == res.heater_flow


def test_heater_cut_is_named():
    ts, force, levels, tare = _sweep(q_melt=40.0, q_skip=50.0)
    ht = np.arange(0.0, ts[-1], 0.1)
    q_at = np.zeros_like(ht)
    for lv in levels:
        q_at[(ht >= lv.t_start) & (ht < lv.t_end)] = lv.flow
    # the head stops heating from 26 mm3/s on: power 0, the nozzle cools
    cut = q_at >= 26.0
    temp = np.where(cut, 200.0, 245.0)
    power = np.where(cut, 0.0, 0.5)
    res = fl.analyse_flow(ts, force, levels, tare, heater_t=ht, heater_temp=temp,
                          heater_target=np.full_like(ht, 245.0), heater_power=power)
    assert res.heater_cut and res.heater_flow == pytest.approx(26.0, abs=0.01)
    assert any("chauffe coupée" in n for n in res.notes)


@pytest.mark.parametrize("cut", ["power", "target"])
def test_module_stops_when_heater_cuts(tmp_path, cut):
    printer, mod = _setup(tmp_path)
    ext = printer.toolhead.extruder
    gcode = printer.gcode
    run = gcode.run_script_from_command
    seen = []

    def spy(script):
        run(script)
        parts = script.split()
        sweeping = mod._activity.get("state") == "flow"
        if sweeping and parts and parts[0] == "G1" and any(x.startswith("F") for x in parts):
            feed = float([x for x in parts if x.startswith("F")][0][1:]) / 60.0
            seen.append(feed * AREA)
            if feed * AREA > 15.0:
                if cut == "power":
                    ext.power, ext.temp = 0.0, ext.target - 8.0
                else:
                    ext.target = 0.0
    gcode.run_script_from_command = spy
    mod.cmd_INDX_MAX_FLOW(FakeGcmd(printer, {"TEMP": 245, "FILAMENT": "ABS"}))
    out = "\n".join(gcode.responses)
    word = "chauffe coupée" if cut == "power" else "consigne de la buse est passée à 0"
    assert word in out
    assert max(seen) < 18.0, max(seen)


def test_module_reports_coil_overvoltage(tmp_path):
    printer, mod = _setup(tmp_path)
    ext = printer.toolhead.extruder
    reports = []

    class FakeIndxHeater:
        def _process_report_nozzle_temp(self, params):
            reports.append(params)

    ih = FakeIndxHeater()

    class Ctl:
        indx_heater = ih
    heater = ext.get_heater()
    heater.control = Ctl()
    ext.get_heater = lambda: heater

    def report(ov, power):
        ih._process_report_nozzle_temp({"overvoltage": ov, "power": int(power * 1e6),
                                        "nozzle": int((ext.temp + 273.15) * 100)})
    report(0, 0.5)
    gcode = printer.gcode
    run = gcode.run_script_from_command
    state = {"n": 0}

    def spy(script):
        run(script)
        if mod._activity.get("state") == "flow" and script.startswith("G1"):
            state["n"] += 1
            report(1 if state["n"] > 6 else 0, 0.0 if state["n"] > 6 else 0.5)
    gcode.run_script_from_command = spy
    mod.cmd_INDX_MAX_FLOW(FakeGcmd(printer, {"TEMP": 245, "FILAMENT": "ABS"}))
    out = "\n".join(gcode.responses)
    assert "surtension de sa bobine" in out and "0 -> 1" in out
    assert len(reports) > 6     # Kalico's own handler still gets every report
    js = [f for f in os.listdir(os.path.join(str(tmp_path), "indx_auto_pa"))
          if f.startswith("flow_") and f.endswith(".json")][0]
    data = json.load(open(os.path.join(str(tmp_path), "indx_auto_pa", js)))
    assert data["overvoltage_events"] and data["overvoltage_events"][0][1:3] == [0, 1]


def test_flow_wait_lead_lets_the_queue_run_down(tmp_path):
    printer, mod = _setup(tmp_path)
    clock = {"t": 0.0}

    class Th:
        def get_last_move_time(self):
            return 4.0

    class Mcu:
        def estimated_print_time(self, eventtime):
            clock["t"] += 0.25
            return clock["t"]
    mod._flow_wait_lead(Th(), Mcu())
    left = 4.0 - clock["t"]
    assert 0.0 < left <= indx_auto_pa.FLOW_LEAD


def test_power_law_fit():
    q = np.linspace(4, 20, 12)
    f = 55.0 * q ** 0.62 + 30.0
    a, b, c, rstd, r2 = fl.fit_power_law(q, f)
    assert b == pytest.approx(0.62, abs=0.02)
    assert r2 > 0.999


def _setup(tmp_path, cfg=None, **sim):
    kw = dict(flow=True, q_melt=22.0, q_skip=29.0, seed=4)
    kw.update(sim)
    printer = FakePrinter(str(tmp_path), kw, 0)
    mod = indx_auto_pa.load_config(FakeConfig(printer, cfg))
    printer.handlers["klippy:ready"]()
    return printer, mod


def test_module_end_to_end(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.cmd_INDX_MAX_FLOW(FakeGcmd(printer, {"TEMP": 230, "FILAMENT": "PETG"}))
    last = mod._last_flow
    assert last["limit_flow"] is not None and 20.5 <= last["limit_flow"] <= 26.5, last
    assert last["max_flow"] < last["limit_flow"]
    # only extrude-only moves during the sweep, no XY wobble
    th = printer.toolhead
    assert all(r > 0 for _, _, r in th.legs)
    assert printer.fan.status["speed"] == pytest.approx(0.5, abs=0.01)
    files = os.listdir(os.path.join(str(tmp_path), "indx_auto_pa"))
    assert {f.rsplit(".", 1)[1] for f in files} == {"json", "csv", "html", "npz"}
    js = [f for f in files if f.endswith(".json") and f != "profiles.json"][0]
    data = json.load(open(os.path.join(str(tmp_path), "indx_auto_pa", js)))
    assert data["kind"] == "max_flow" and data["filament"] == "PETG"
    out = "\n".join(printer.gcode.responses)
    assert "débit max conseillé" in out


def test_module_refuses_beyond_max_extrude_only_velocity(tmp_path):
    printer, mod = _setup(tmp_path)
    printer.toolhead.extruder.max_e_velocity = 10.0
    with pytest.raises(CmdError):
        mod.cmd_INDX_MAX_FLOW(FakeGcmd(printer, {"TEMP": 230}))


def test_module_refuses_too_much_filament(tmp_path):
    printer, mod = _setup(tmp_path)
    with pytest.raises(CmdError):
        mod.cmd_INDX_MAX_FLOW(FakeGcmd(printer, {"TEMP": 230, "MAX": 45, "DWELL": 6,
                                                 "MAXFILAMENT": 300}))


def test_flow_json_has_curves(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.cmd_INDX_MAX_FLOW(FakeGcmd(printer, {"TEMP": 230, "APPLY": 0}))
    d = os.path.join(str(tmp_path), "indx_auto_pa")
    data = json.load(open(os.path.join(d, [f for f in os.listdir(d) if f.endswith(".json") and f != "profiles.json"][0])))
    c = data["curves"]
    assert len(c["flow"]) == len(c["force_mean"]) == len(c["fit"])
    assert 100 < len(c["capture_t"]) <= 1600
    json.loads(json.dumps(data), parse_constant=lambda x: pytest.fail("NaN in json"))


def test_flow_stops_before_the_heat_watch_on_the_heater_model(tmp_path):
    """Kalico's INDX heater model running ahead of the reading (a filament
    term too small): the sweep stops before the INDX heat watch would set the
    target to 0, and the limit is the model's."""
    printer, mod = _setup(tmp_path)
    ext = printer.lookup_object("toolhead").extruder
    ext.model_k = 1.4                     # 35 C at 25 mm3/s, 38.5 C at 27.5
    res, meta, rid = mod.cmd_INDX_MAX_FLOW(FakeGcmd(printer, {
        "TEMP": 240, "FILAMENT": "ABS", "MIN": 5, "MAX": 34, "STEP": 2.5}))
    assert meta["model_stop"] and meta["model_limit"] == 50.0
    assert "modèle de chauffe de Kalico" in meta["aborted"]
    assert max(meta["flows"]) <= 25.0                     # never past the gap of 35 C
    assert res.model_flow == max(meta["flows"])
    out = "\n".join(printer.gcode.responses)
    assert "écart au modèle de chauffe (Kalico)" in out
    assert "LOAD_FILAMENT TOOL=" in out and "MEASURE=1" in out
    data = json.load(open(os.path.join(mod.results_dir, rid + ".json")))
    assert data["markers"]["model"] == res.model_flow


def test_flow_analysis_reads_the_model_gap():
    import numpy as np
    from indx_auto_pa import flow as fl
    t, f, levels = [], [], []
    t0 = 2.0
    for i, q in enumerate([5, 10, 15, 20, 25, 30]):
        tt = np.linspace(t0, t0 + 1.99, 200)
        t.extend(tt)
        f.extend(-(40.0 * q + 200.0) + 0 * tt)
        levels.append(fl.FlowLevel(flow=q, feed=q / 2.405, t_start=t0, t_end=t0 + 2.0))
        t0 += 2.0
    t = list(np.linspace(0, 1.4, 50)) + t
    f = [0.0] * 50 + f
    gt = np.arange(2.0, t0, 0.1)
    gap = np.array([1.2 * levels[min(5, int((x - 2.0) // 2))].flow for x in gt])
    res = fl.analyse_flow(t, f, levels, (0, 1.5), heater_gap_t=gt, heater_gap=gap, gap_limit=35.0)
    assert res.model_flow == 30 and res.limit_flow == 30 and res.limit_source == fl.MARKER_LABELS["model"]
    assert abs(res.levels[2].gap_max - 18.0) < 1e-6
    res = fl.analyse_flow(t, f, levels[:4], (0, 1.5), heater_gap_t=gt, heater_gap=gap, gap_limit=35.0,
                          model_stop=True)
    assert res.model_flow == 20
