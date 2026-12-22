"""Filament profiles: kept after a measurement, filled from what INDX knows,
applied with INDX_AUTO_PA_USE, edited with INDX_AUTO_PA_PROFILE."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "klipper_extras"))

from fake_klippy import CmdError, FakeConfig, FakeGcmd, FakePrinter, FakeStatusObj  # noqa: E402
import indx_auto_pa  # noqa: E402
from indx_auto_pa import profiles as pf  # noqa: E402

PRESETS = {"PLA": {"temp": 210, "density": 1.24}, "PETG": {"temp": 240, "density": 1.27},
           "ABS": {"temp": 245, "density": 1.04}}


def _setup(tmp_path, loaded=None, sim=None, flow=False):
    kw = dict(flow=True, q_melt=22.0, q_skip=29.0, seed=4) if flow else dict(k_true=0.04, seed=3)
    kw.update(sim or {})
    printer = FakePrinter(str(tmp_path), kw, 0)
    svv = {"active_tool": 0}
    for k, v in (loaded or {}).items():
        svv["t0_" + k] = v
    printer.objects["save_variables"] = FakeStatusObj({"variables": svv})
    printer.objects["gcode_macro LOAD_FILAMENT"] = FakeStatusObj({"filament_presets": PRESETS})
    mod = indx_auto_pa.load_config(FakeConfig(printer))
    printer.handlers["klippy:ready"]()
    return printer, mod


def test_clean_name():
    assert pf.clean_name("pla silk") == "PLA_SILK"
    assert pf.clean_name("PETG-CF+") == "PETG-CF+"
    assert pf.clean_name("a/b") is None and pf.clean_name("") is None


def test_measurement_fills_in_from_indx_and_saves_the_profile(tmp_path):
    printer, mod = _setup(tmp_path, loaded={"material": "ABS", "temp": 245, "nozzle": 0.4})
    # no FILAMENT, no TEMP: the loaded material and its load temperature
    mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"APPLY": 0}))
    assert "M109 S245.0" in printer.gcode.log                # heated to it (then switched off)
    p = mod.profiles.get("ABS")
    assert p and abs(p["pa"]["k"] - 0.04) < 0.007 and p["pa"]["temp"] == 245
    assert p["nozzle"] == 0.4 and p["material"] == "ABS"
    out = "\n".join(printer.gcode.responses)
    assert "filament chargé dans T0 : ABS" in out and "Profil ABS : K" in out
    # kept on disk, read back by a new module (a restart)
    data = json.load(open(os.path.join(str(tmp_path), "indx_auto_pa", "profiles.json")))
    assert "ABS" in data["profiles"]
    printer2, mod2 = _setup(tmp_path)
    assert mod2.profiles.get("abs")["pa"]["k"] == p["pa"]["k"]


def test_preset_temperature_when_nothing_is_loaded(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"FILAMENT": "petg", "APPLY": 0, "SAVE_PROFILE": 0}))
    assert "M109 S240.0" in printer.gcode.log                # heated to it (then switched off)
    assert "préréglage INDX PETG" in "\n".join(printer.gcode.responses)
    assert mod.profiles.get("PETG") is None          # SAVE_PROFILE=0


def test_profile_temperature_wins_over_the_preset(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "PLA_SILK", "MATERIAL": "PLA",
                                                    "TEMP": 225}))
    mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"FILAMENT": "PLA_SILK", "APPLY": 0}))
    assert "M109 S225.0" in printer.gcode.log                # heated to it (then switched off)
    assert mod.profiles.get("PLA_SILK")["pa"]["k"] > 0


def test_max_flow_goes_into_the_same_profile(tmp_path):
    printer, mod = _setup(tmp_path, loaded={"material": "PETG", "temp": 240}, flow=True)
    mod.cmd_INDX_MAX_FLOW(FakeGcmd(printer, {}))
    p = mod.profiles.get("PETG")
    assert p["flow"]["max_flow"] == pytest.approx(mod._last_flow["max_flow"], abs=0.05)
    assert p["flow"]["temp"] == 240 and "pa" not in p


def test_use_applies_the_loaded_filaments_profile(tmp_path):
    printer, mod = _setup(tmp_path, loaded={"material": "ABS"})
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "ABS", "K": 0.052}))
    mod.cmd_INDX_AUTO_PA_USE(FakeGcmd(printer, {}))
    assert printer.applied[-1] == pytest.approx(0.052)
    # by material: a profile of another name made of ABS
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "ABS", "DELETE": 1}))
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "ABS_GF", "MATERIAL": "ABS",
                                                    "K": 0.03}))
    mod.cmd_INDX_AUTO_PA_USE(FakeGcmd(printer, {}))
    assert printer.applied[-1] == pytest.approx(0.03)


def test_use_without_a_profile(tmp_path):
    printer, mod = _setup(tmp_path, loaded={"material": "PC"})
    with pytest.raises(CmdError):
        mod.cmd_INDX_AUTO_PA_USE(FakeGcmd(printer, {}))
    mod.cmd_INDX_AUTO_PA_USE(FakeGcmd(printer, {"QUIET": 1}))
    assert not printer.applied and "rien changé" in printer.gcode.responses[-1]


def test_profile_command_list_edit_clear_delete(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {}))
    assert "aucun profil" in printer.gcode.responses[-1]
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "pla", "K": 0.045, "MAX_FLOW": 18,
                                                    "NOTE": "rouge"}))
    p = mod.profiles.get("PLA")
    assert p["pa"]["source"] == "manuel" and p["flow"]["max_flow"] == 18 and p["note"] == "rouge"
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {}))
    assert "PLA" in printer.gcode.responses[-1] and "K 0.0450" in printer.gcode.responses[-1]
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "PLA", "CLEAR": "FLOW"}))
    assert "flow" not in mod.profiles.get("PLA")
    with pytest.raises(CmdError):
        mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "a/b"}))
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "PLA", "DELETE": 1}))
    assert mod.profiles.get("PLA") is None


def test_status_for_macros_and_the_page(tmp_path):
    printer, mod = _setup(tmp_path, loaded={"material": "ABS", "temp": 245, "name": "Noir"})
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "ABS", "K": 0.05}))
    st = mod.get_status(0.0)
    assert st["profiles"]["ABS"]["pa"]["k"] == 0.05
    assert st["loaded"] == {"tool": 0, "material": "ABS", "temp": 245.0, "name": "Noir",
                            "heat": "none"}
    assert st["presets"] == {"PLA": 210, "PETG": 240, "ABS": 245}


def test_prune_keeps_the_profiles(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.keep_results = 1
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "PLA", "K": 0.04}))
    for i in range(2):
        mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"FILAMENT": "PETG", "APPLY": 0}))
    files = os.listdir(os.path.join(str(tmp_path), "indx_auto_pa"))
    assert "profiles.json" in files
    assert len([f for f in files if f.endswith(".json") and f != "profiles.json"]) == 1


def test_unreadable_file_is_set_aside(tmp_path):
    d = os.path.join(str(tmp_path), "indx_auto_pa")
    os.makedirs(d)
    open(os.path.join(d, "profiles.json"), "w").write("{oops")
    store = pf.ProfileStore(d)
    assert store.profiles == {} and os.path.exists(os.path.join(d, "profiles.json.bad"))


def test_brand_fields_range_warning_and_temps(tmp_path):
    from indx_auto_pa import profiles as pf_
    st = pf_.ProfileStore(str(tmp_path))
    p = st.set_brand("sunlu_pla+", material="PLA", brand="SUNLU", product="PLA+",
                     temp_min=205.0, temp_max=235.0, bed_min=50.0, bed_max=60.0,
                     density=1.23, ofd="brands/sunlu/materials/PLA/filaments/pla+.json",
                     orca="SUNLU PLA+ @System")
    assert p["name"] == "SUNLU_PLA+" and p["material"] == "PLA"
    assert p["brand"]["orca"] == "SUNLU PLA+ @System" and p["brand"]["density"] == 1.23
    # reloaded from disk
    assert pf_.ProfileStore(str(tmp_path)).get("SUNLU_PLA+")["brand"]["temp_max"] == 235.0
    assert pf_.range_warning(p, 220) is None
    assert "au-dessus de la plage de SUNLU PLA+ (205-235 °C)" in pf_.range_warning(p, 245)
    assert "sous la plage" in pf_.range_warning(p, 195)
    # "" clears one field, CLEAR=BRAND (clear_brand) all of them
    p = st.set_brand("SUNLU_PLA+", orca="")
    assert "orca" not in p["brand"] and p["brand"]["brand"] == "SUNLU"
    with pytest.raises(ValueError):
        st.set_brand("SUNLU_PLA+", temp_min=250.0)
    p = st.edit("SUNLU_PLA+", clear_brand=True)
    assert "brand" not in p
    # INDX_FLOW_TEMPS defaults kept inside the range
    assert pf_.range_temps(230.0, 205.0, 235.0) == [215.0, 220.0, 225.0, 230.0, 235.0]
    # the temperature picked last time at the bottom of the range: still five
    assert pf_.range_temps(240.0, 240.0, 260.0) == [240.0, 245.0, 250.0, 255.0, 260.0]
    assert pf_.range_temps(240.0, 240.0, 250.0) == [240.0, 245.0, 250.0]
    assert pf_.range_temps(None, 205.0, 235.0) == [210.0, 215.0, 220.0, 225.0, 230.0]
    assert pf_.range_temps(245.0, None, None) == [235.0, 240.0, 245.0, 250.0, 255.0]
    assert pf_.range_temps(None, None, None) == []
    narrow = pf_.range_temps(260.0, 200.0, 220.0)
    assert narrow and min(narrow) >= 200.0 and max(narrow) <= 220.0 and len(narrow) >= 2


def test_profile_command_brand(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {
        "NAME": "SUNLU_PLA+", "MATERIAL": "PLA", "TEMP": 250, "BRAND": "SUNLU", "PRODUCT": "PLA+ 2.0",
        "TEMP_MIN": 205, "TEMP_MAX": 235, "DENSITY": 1.23, "ORCA": "SUNLU PLA+ 2.0 @System"}))
    out = printer.gcode.responses[-1]
    assert "[SUNLU PLA+ 2.0 205-235 °C]" in out
    assert "Attention : 250 °C est au-dessus de la plage de SUNLU PLA+ 2.0" in out
    st = mod.get_status(0)["profiles"]["SUNLU_PLA+"]
    assert st["brand"]["orca"] == "SUNLU PLA+ 2.0 @System"
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "SUNLU_PLA+", "CLEAR": "BRAND"}))
    assert "brand" not in mod.get_status(0)["profiles"]["SUNLU_PLA+"]


def test_flow_ratio_typed_in(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "PLA", "FLOW_RATIO": 0.973}))
    p = mod.profiles.get("PLA")
    assert p["flow_ratio"]["value"] == 0.973 and p["flow_ratio"]["source"] == "manuel"
    assert "flow ratio 0.973" in printer.gcode.responses[-1]
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "PLA", "CLEAR": "FLOW_RATIO"}))
    assert "flow_ratio" not in mod.profiles.get("PLA")


def test_measurement_with_another_nozzle_keeps_the_profiles(tmp_path):
    printer, mod = _setup(tmp_path, loaded={"material": "ABS", "temp": 245, "nozzle": 0.4})
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "ABS_06", "MATERIAL": "ABS", "TEMP": "250",
                                                    "NOZZLE": "0.6"}))
    mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"FILAMENT": "ABS_06"}))
    p = mod.profiles.get("ABS_06")
    assert p["nozzle"] == 0.6                    # not replaced by the tool's 0.4
    assert p["pa"]["nozzle"] == 0.4              # the measurement says what it was made with
    out = "\n".join(printer.gcode.responses)
    assert "buse de 0.4 mm, le profil ABS_06 est pour une buse de 0.6 mm" in out
    # the same nozzle: no warning; a profile without a nozzle takes the tool's
    printer.gcode.responses.clear()
    mod.cmd_INDX_AUTO_PA(FakeGcmd(printer, {"FILAMENT": "ABS"}))
    assert mod.profiles.get("ABS")["nozzle"] == 0.4
    assert "est pour une buse" not in "\n".join(printer.gcode.responses)


def test_retraction_typed_in(tmp_path):
    printer, mod = _setup(tmp_path)
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "PLA", "RETRACT": "0.6", "RETRACT_SPEED": "40"}))
    r = mod.profiles.get("PLA")["retract"]
    assert r["length"] == 0.6 and r["speed"] == 40 and r["source"] == "manuel"
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "PLA", "CLEAR": "RETRACT"}))
    assert "retract" not in mod.profiles.get("PLA")


HC = {"PLA": {"temp": 210, "density": 1.24, "hc": 2.4}, "ABS": {"temp": 245, "density": 1.04, "hc": 1.4}}


def _with_hc(printer):
    printer.objects["gcode_macro LOAD_FILAMENT"].status["filament_presets"] = HC


def test_filament_heat_state_as_indx_reads_it(tmp_path):
    printer, mod = _setup(tmp_path, loaded={"material": "ABS", "temp": 245})
    _with_hc(printer)
    svv = printer.objects["save_variables"].status["variables"]
    assert mod._loaded()["heat"] == "none"
    svv.update(t0_fil_density=1.04, t0_fil_hc=1.4)
    assert mod._loaded()["heat"] == "preset" and mod._loaded()["dhc"] == 1.456
    svv.update(t0_fil_density=1.0, t0_fil_hc=2.05)
    assert mod._loaded()["heat"] == "measured"
    # no INDX Suite: nothing said
    del printer.objects["gcode_macro LOAD_FILAMENT"]
    assert "heat" not in mod._loaded()


def test_filament_heat_measured_kept_and_restored(tmp_path):
    printer, mod = _setup(tmp_path, loaded={"material": "ABS", "temp": 245, "color": "a03020",
                                            "fil_density": 1.04, "fil_hc": 1.4})
    _with_hc(printer)
    mod.cmd_INDX_FILAMENT_HEAT(FakeGcmd(printer, {"FILAMENT": "ESUN_ABS", "TEMP": 250}))
    # LOAD_FILAMENT needs TYPE= or TEMP=; the material and colour INDX has stay
    assert "LOAD_FILAMENT TOOL=0 TYPE=ABS TEMP=250 MEASURE=1 COLOR=a03020" in printer.gcode.log
    heat = mod.profiles.get("ESUN_ABS")["heat"]
    assert heat["dhc"] == 2.1234 and heat["preset"] == 1.456 and heat["temp"] == 250
    assert printer.gcode.log[-1] == "M104 S0"
    # another load put the preset back: the kept value returns, cold
    svv = printer.objects["save_variables"].status["variables"]
    svv.update(t0_fil_density=1.04, t0_fil_hc=1.4)
    printer.gcode.log.clear()
    mod.cmd_INDX_FILAMENT_HEAT(FakeGcmd(printer, {"RESTORE": 1, "FILAMENT": "ESUN_ABS"}))
    assert printer.gcode.log == ["SET_TOOL_FILAMENT TOOL=0 DENSITY=1.0 HEAT_CAPACITY=2.1234"]
    assert mod._loaded()["heat"] == "measured"
    with pytest.raises(CmdError):
        mod.cmd_INDX_FILAMENT_HEAT(FakeGcmd(printer, {"RESTORE": 1, "FILAMENT": "NOPE"}))


@pytest.mark.parametrize("state", ["printing", "paused"])
def test_a_command_during_a_print_never_cuts_its_heaters(tmp_path, state):
    printer, mod = _setup(tmp_path, loaded={"material": "ABS", "temp": 245})
    _with_hc(printer)
    printer.objects["heater_bed"] = object()
    printer.objects["print_stats"] = FakeStatusObj({"state": state})
    cmds = [mod.cmd_INDX_FILAMENT_HEAT]
    if state == "printing":
        cmds += [mod.cmd_INDX_AUTO_PA, mod.cmd_INDX_MAX_FLOW, mod.cmd_INDX_FLOW_TEMPS,
                 mod.cmd_INDX_RETRACT_TEST, mod.cmd_INDX_PA_MODEL]
    for fn in cmds:
        with pytest.raises(CmdError):
            fn(FakeGcmd(printer, {"FILAMENT": "ABS", "TEMP": 245}))
    assert not [x for x in printer.gcode.log if x.startswith(("M104", "M109", "M140", "LOAD_FILAMENT"))]
