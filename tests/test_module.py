import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "klipper_extras"))

from fake_klippy import CmdError, FakeConfig, FakeGcmd, FakePrinter  # noqa: E402
import indx_auto_pa  # noqa: E402


def _setup(tmp_path, active_tool=0, k_true=0.04, cfg=None):
    printer = FakePrinter(str(tmp_path), dict(k_true=k_true, seed=3), active_tool)
    mod = indx_auto_pa.load_config(FakeConfig(printer, cfg))
    printer.handlers["klippy:ready"]()
    return printer, mod


def test_end_to_end_sweep(tmp_path):
    printer, mod = _setup(tmp_path)
    gcmd = FakeGcmd(printer, {"TEMP": 220, "FILAMENT": "PLA test", "KEND": 0.08})
    mod.cmd_INDX_AUTO_PA(gcmd)
    last = mod._last
    assert last["k_opt"] is not None
    assert abs(last["k_opt"] - 0.04) <= 0.006, (last["k_opt"], last["estimates"])
    th = printer.toolhead
    # PA put back to what it was (0, the INDX gate value) and never switched
    # from 0 to on while the extruder was moving
    assert th.extruder.extruder_stepper.pressure_advance == 0.0
    assert th.extruder.extruder_stepper.zero_to_on_while_moving == 0
    # K never 0 during the sweep
    sweep_ks = [k for t, k in th.pa_changes[1:-1]]
    assert min(sweep_ks) > 0
    # result handed to SET_PRESSURE_ADVANCE (no EXTRUDER=), fan and accel back
    assert printer.applied and abs(printer.applied[-1] - last["k_opt"]) < 1e-3
    assert printer.fan.status["speed"] == pytest.approx(0.5, abs=0.01)
    assert th.max_accel == 3200.0
    files = os.listdir(os.path.join(str(tmp_path), "indx_auto_pa"))
    assert {f.rsplit(".", 1)[1] for f in files} == {"json", "csv", "html", "npz"}
    js = [f for f in files if f.endswith(".json") and f != "profiles.json"][0]
    data = json.load(open(os.path.join(str(tmp_path), "indx_auto_pa", js)))
    assert data["filament"] == "PLA_TEST"
    out = "\n".join(printer.gcode.responses)
    assert "K recommandé" in out


def test_refuses_without_tool(tmp_path):
    printer, mod = _setup(tmp_path, active_tool=-1)
    with pytest.raises(CmdError):
        mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"TEMP": 220}))


def test_refuses_cold_without_temp(tmp_path):
    printer, mod = _setup(tmp_path)
    with pytest.raises(CmdError):
        mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {}))


def test_wobble_auto_respects_cross_section(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"TEMP": 220, "KSTART": 0.02, "KEND": 0.06,
                                            "APPLY": 0}))
    # no "Move exceeds maximum extrusion": the sweep ran with cross_section 50
    assert mod._last["k_opt"] is not None
    assert not printer.applied


def test_result_json_has_curves_for_the_interface(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"TEMP": 220, "FILAMENT": "PLA", "APPLY": 0}))
    d = os.path.join(str(tmp_path), "indx_auto_pa")
    data = json.load(open(os.path.join(d, [f for f in os.listdir(d) if f.endswith(".json") and f != "profiles.json"][0])))
    c = data["curves"]
    assert data["kind"] == "pressure_advance"
    assert len(c["ks"]) == len(c["bd_cost"]) == len(c["cycles"]) == len(data["ks"])
    assert c["cycle_t_ms"] and all(len(tr) == len(c["cycle_t_ms"]) for tr in c["cycles"] if tr)
    # strict JSON for the browser: no NaN
    json.loads(json.dumps(data), parse_constant=lambda x: pytest.fail("NaN in json"))


def test_suite_settings_card_overrides_defaults(tmp_path):
    from fake_klippy import FakeStatusObj
    printer, mod = _setup(tmp_path)
    printer.objects["gcode_macro _INDX_AUTO_PA"] = FakeStatusObj(
        {"kend": 0.05, "kstep": 0.01, "cycles": 5, "sensor_delay_ms": 2.0})
    mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"TEMP": 220, "APPLY": 0}))
    d = os.path.join(str(tmp_path), "indx_auto_pa")
    data = json.load(open(os.path.join(d, [f for f in os.listdir(d) if f.endswith(".json") and f != "profiles.json"][0])))
    assert data["k_range"] == pytest.approx([0.001, 0.05]) and data["ks"][-1] == pytest.approx(0.05)
    assert data["mode"] == "secant" and len(data["ks"]) <= 6
    assert data["cycles"] == 5 and data["sensor_delay"] == pytest.approx(0.002)
    st = mod.get_status(0.0)
    assert st["activity"]["state"] == "idle" and st["last"]["k_opt"] is not None
