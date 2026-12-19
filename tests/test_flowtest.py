"""INDX_FLOW_RATIO_TEST: the blocks of Orca's flow ratio test, made here with
Orca's extrusion rule, line widths and start G-code."""
import math
import os
import re
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "klipper_extras"))

from fake_klippy import CmdError, FakeConfig, FakeGcmd, FakePrinter, FakeStatusObj  # noqa: E402
import indx_auto_pa  # noqa: E402
from indx_auto_pa import flowtest as ft  # noqa: E402
from indx_auto_pa import slicer as sl  # noqa: E402

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "orca_abs_voron.gcode")
START = ("INDX_PRINT_START BED=[bed_temperature_initial_layer_single] "
         "EXTRUDER={nozzle_temperature_initial_layer[initial_tool]} TOOL=[initial_tool] "
         "TOOLS={if is_extruder_used[0]}0,{endif} TEMPS={nozzle_temperature_initial_layer[0]} "
         "MATERIALS={filament_type[0]} NOZZLES={nozzle_diameter[0]} FLOWS={filament_flow_ratio[0]}")


def test_extrusion_rule_matches_orca():
    # a line of an Orca 2.5.3 file (internal solid infill, 0.4 x 0.2, 1.75 mm,
    # flow ratio 0.95): G1 X209.35 Y185.551 E1.96602 from X139.65 Y185.551
    e = (209.35 - 139.65) * ft.cross(0.399999, 0.2) / (math.pi * 0.875 ** 2) * 0.95
    assert e == pytest.approx(1.96602, abs=5e-5)
    assert ft.ratios(0.95, 0.01, 11) == [0.9, 0.91, 0.92, 0.93, 0.94, 0.95, 0.96, 0.97, 0.98, 0.99, 1.0]
    assert ft.ratios(0.97, 0.005, 9)[0] == 0.95 and ft.ratios(0.97, 0.005, 9)[-1] == 0.99


def test_renders_orca_start_gcode():
    s = sl.read_gcode(FIX)["settings"]
    assert sl.value(s, "machine_start_gcode") == START
    v = ft.variables(s, {"nozzle_temperature_initial_layer": [240], "bed_temperature_initial_layer_single": 110,
                         "filament_type": ["ABS"], "filament_flow_ratio": [0.97]})
    assert ft.render(START, v) == ("INDX_PRINT_START BED=110 EXTRUDER=240 TOOL=0 TOOLS=0, TEMPS=240 "
                                   "MATERIALS=ABS NOZZLES=0.4 FLOWS=0.97")
    assert ft.render("{if is_extruder_used[1]}a{else}b{endif}[nozzle_temperature_0] [notavar]",
                     ft.variables(s, {})) == "b245 [notavar]"
    assert ft.render('{if filament_type[0]=="PLA"}p{elsif filament_type[0]=="ABS"}a{endif}', v) == "a"
    with pytest.raises(ft.TemplateError):
        ft.render("{nozzle_temperature[0] + 5}", v)


def test_bed_and_area():
    s = sl.read_gcode(FIX)["settings"]
    assert ft.bed_temp(s, "ABS")[:2] == (110.0, 105.0)        # High Temp Plate of the file
    assert ft.bed_temp(s, "PLA")[:2] == (60, 60)              # another material: default
    assert ft.bed_temp({}, "PETG", {"brand": {"bed_min": 70, "bed_max": 90}})[:2] == (80, 80)
    assert ft.bed_area(s) == (0.0, 0.0, 349.0, 350.0)


def _parse(text):
    """Per block: E per mm / Orca's rule, max volumetric flow, extents."""
    ratios = {int(a): float(b) for a, b in re.findall(r"(\d+)=([0-9.]+)", text.splitlines()[2])}
    x = y = w = h = obj = None
    per = {}
    vmax, xs, ys = 0.0, [], []
    area = math.pi * 0.875 ** 2
    for line in text.splitlines():
        if line.startswith(";WIDTH:"):
            w = float(line[7:])
        elif line.startswith(";HEIGHT:"):
            h = float(line[8:])
        elif line.startswith("EXCLUDE_OBJECT_START"):
            obj = int(line.rsplit("_", 1)[1])
        elif line.startswith("EXCLUDE_OBJECT_END"):
            obj = None
        elif line.startswith("G1 "):
            p = {t[0]: float(t[1:]) for t in line[3:].split() if t[0] in "XYZEF"}
            nx, ny = p.get("X", x), p.get("Y", y)
            if "E" in p and p["E"] > 0 and ("X" in p or "Y" in p):
                ln = math.hypot(nx - x, ny - y)
                per.setdefault(obj, []).append(p["E"] / ln / (ft.cross(w, h) / area))
                vmax = max(vmax, p["F"] / 60.0 * ft.cross(w, h))
                xs += [x, nx]
                ys += [y, ny]
            x, y = nx, ny
    return ratios, per, vmax, (min(xs), min(ys), max(xs), max(ys))


def test_generated_test_follows_orca_rule():
    s = sl.read_gcode(FIX)["settings"]
    v = ft.variables(s, {"nozzle_temperature_initial_layer": [245], "bed_temperature_initial_layer_single": 110})
    out = ft.generate({"name": "ABS", "material": "ABS", "temp": 245, "bed": 110, "bed_other": 105,
                       "ratios": ft.ratios(0.95, 0.01, 11), "k": 0.03, "retract": 0.8, "retract_speed": 35,
                       "max_vol": 12.0, "settings": s, "area": ft.bed_area(s), "fan": 0,
                       "start": "INDX_AUTO_PA_CHECK QUIET=1\n" + ft.render(START, v),
                       "end": "INDX_PRINT_END"})
    text = out["gcode"]
    ratios, per, vmax, ext = _parse(text)
    assert len(per) == 11 and len(out["blocks"]) == 11
    for n, vals in per.items():
        assert min(vals) == pytest.approx(ratios[n], abs=0.0012)
        assert max(vals) == pytest.approx(ratios[n], abs=0.0012)
    assert vmax <= 12.0 + 1e-6                       # the profile's max flow caps speeds
    assert 20 < ext[0] and ext[2] < 329 and 20 < ext[1] and ext[3] < 330
    lines = text.splitlines()
    # the objects come before the start (adaptive mesh), the check line is dropped
    i_start = lines.index("INDX_PRINT_START BED=110 EXTRUDER=245 TOOL=0 TOOLS=0, TEMPS=245 "
                          "MATERIALS=ABS NOZZLES=0.4 FLOWS=0.95")
    assert all(i < i_start for i, ln in enumerate(lines) if ln.startswith("EXCLUDE_OBJECT_DEFINE"))
    assert not any("INDX_AUTO_PA_CHECK" in ln for ln in lines)
    assert "SET_PRESSURE_ADVANCE ADVANCE=0.0300" in lines and "M83 ; relative extrusion" in lines
    assert lines[-2:] == ["INDX_PRINT_END", "TURN_OFF_HEATERS"] and "M140 S105" in lines
    assert sum(1 for ln in lines if ln == ";LAYER_CHANGE") == ft.LAYERS
    assert sum(1 for ln in lines if ln == ";TYPE:Top surface") == 11
    assert 300 < out["time_s"] < 3600


def test_too_many_blocks_for_the_bed():
    with pytest.raises(ValueError):
        ft.layout(15, (0, 0, 120, 120))


class FakeSd:
    def __init__(self, folder):
        self.sdcard_dirname = folder

    def get_status(self, eventtime):
        return {"file_path": None}


def _setup(tmp_path, values=None):
    gdir = tmp_path / "gcodes"
    gdir.mkdir()
    shutil.copy(FIX, gdir / "part_ABS.gcode")
    os.makedirs(str(tmp_path / "config"), exist_ok=True)
    printer = FakePrinter(str(tmp_path / "config"), {}, 0)
    printer.objects["virtual_sdcard"] = FakeSd(str(gdir))
    printer.objects["save_variables"] = FakeStatusObj({"variables": {"active_tool": 0, "t0_material": "ABS"}})
    mod = indx_auto_pa.load_config(FakeConfig(printer, values or {}))
    printer.handlers["klippy:ready"]()
    mod.profiles.edit("ABS", material="ABS", temp=250.0, k=0.035)
    mod.profiles.record_flow("ABS", 20.0, temp=250.0, limit=24.0)
    mod.profiles.record_retract("ABS", 0.6, speed=40)
    return printer, mod, gdir


def test_command_prepares_prints_and_picks(tmp_path):
    printer, mod, gdir = _setup(tmp_path)
    mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS", "PRINT": "1"}))
    out = "\n".join(printer.gcode.responses)
    text = (gdir / "indx_flow_ratio_ABS.gcode").read_text()
    # the profile's temperature, K and retraction; Orca's bed and start
    assert "INDX_PRINT_START BED=110 EXTRUDER=250 " in text and "FLOWS=0.95" in text
    assert "SET_PRESSURE_ADVANCE ADVANCE=0.0350" in text and "G1 E-0.600 F2400" in text
    assert "0.950" in out and "part_ABS.gcode" in out
    assert 'SDCARD_PRINT_FILE FILENAME="indx_flow_ratio_ABS.gcode"' in printer.gcode.log
    test = mod.get_status(0)["profiles"]["ABS"]["flow_test"]
    assert test["file"] == "indx_flow_ratio_ABS.gcode" and len(test["blocks"]) == 11
    assert test["ratios"][0] == 0.9 and test["ratios"][-1] == 1.0     # around Orca's 0.95
    # max flow: 70 % of the 24 mm3/s limit
    assert _parse(text)[2] <= 0.7 * 24 + 1e-6
    # pick the smoothest block
    mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS", "PICK": "8"}))
    p = mod.get_status(0)["profiles"]["ABS"]
    assert p["flow_ratio"]["value"] == 0.97 and p["flow_ratio"]["source"] == "test"
    assert p["flow_test"]["picked"] == 8
    assert "CENTER=0.970 STEP=0.005 COUNT=9" in printer.gcode.responses[-1]
    # finer test around it
    mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS", "STEP": "0.005", "COUNT": "9"}))
    assert mod.get_status(0)["profiles"]["ABS"]["flow_test"]["ratios"][4] == 0.97
    with pytest.raises(CmdError):
        mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS", "PICK": "12"}))


def test_command_start_option_and_errors(tmp_path):
    printer, mod, gdir = _setup(tmp_path, {"flow_test_start": "PRINT_START EXTRUDER={nozzle_temperature[0]} BED=[bed_temperature_initial_layer_single]",
                                           "flow_test_end": "PRINT_END"})
    mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS", "BED": "100", "CENTER": "1.0"}))
    text = (gdir / "indx_flow_ratio_ABS.gcode").read_text()
    assert "PRINT_START EXTRUDER=250 BED=100" in text and text.rstrip().endswith("PRINT_END\nTURN_OFF_HEATERS")
    # an expression the renderer does not know
    mod.flow_test_start = "PRINT_START T={nozzle_temperature[0] + 5}"
    with pytest.raises(CmdError) as e:
        mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS"}))
    assert "flow_test_start" in str(e.value)
    # no Orca file and no option
    mod.flow_test_start = ""
    os.remove(str(gdir / "part_ABS.gcode"))
    with pytest.raises(CmdError) as e:
        mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS"}))
    assert "flow_test_start" in str(e.value)
    with pytest.raises(CmdError):
        mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "NOPE", "PICK": "1"}))


def test_pasted_start_and_end_come_before_the_old_gcode(tmp_path):
    printer, mod, gdir = _setup(tmp_path)
    # what the page shows: the newest Orca G-code's
    mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS", "INFO": "1", "NONCE": "7"}))
    info = mod.get_status(0)["flow_info"]
    assert info["start"] == START and info["start_source"] == "part_ABS.gcode" and info["nonce"] == "7"
    assert info["end"].startswith("INDX_PRINT_END") and not info["pasted"]
    # pasted in the page (config/indx_auto_pa/orca_start.gcode / orca_end.gcode)
    with open(os.path.join(mod.results_dir, "orca_start.gcode"), "w") as f:
        f.write("PRINT_START BED=[bed_temperature_initial_layer_single]\nEXTRUDER={nozzle_temperature[0]}\n")
    with open(os.path.join(mod.results_dir, "orca_end.gcode"), "w") as f:
        f.write("PRINT_END\n")
    mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS", "INFO": "1"}))
    info = mod.get_status(0)["flow_info"]
    assert info["start_source"] == "pasted" and info["end_source"] == "pasted" and info["pasted"]
    mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS"}))
    text = (gdir / "indx_flow_ratio_ABS.gcode").read_text()
    assert "PRINT_START BED=110\nEXTRUDER=250" in text and text.rstrip().endswith("PRINT_END\nTURN_OFF_HEATERS")
    assert "INDX_PRINT_START" not in text
    assert mod.get_status(0)["profiles"]["ABS"]["flow_test"]["start_source"] == "pasted"
    # emptied in the page: back to the old G-code
    for n in ("orca_start.gcode", "orca_end.gcode"):
        open(os.path.join(mod.results_dir, n), "w").close()
    mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS"}))
    assert "INDX_PRINT_START BED=110" in (gdir / "indx_flow_ratio_ABS.gcode").read_text()
    # no Orca G-code at all, but pasted: still works
    os.remove(str(gdir / "part_ABS.gcode"))
    with open(os.path.join(mod.results_dir, "orca_start.gcode"), "w") as f:
        f.write("PRINT_START EXTRUDER={nozzle_temperature[0]} BED=[bed_temperature_initial_layer_single]")
    mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS"}))
    assert "PRINT_START EXTRUDER=250 BED=105" in (gdir / "indx_flow_ratio_ABS.gcode").read_text()


def test_profile_for_another_nozzle_than_the_orca_file(tmp_path):
    printer, mod, gdir = _setup(tmp_path)
    mod.profiles.edit("ABS", nozzle=0.6)
    mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS"}))
    out = "\n".join(printer.gcode.responses)
    assert "pour une buse de 0.4 mm, le profil pour 0.6 mm" in out
    text = (gdir / "indx_flow_ratio_ABS.gcode").read_text()
    assert ";WIDTH:0.630" in text and "NOZZLES=0.6" in text
    assert mod.get_status(0)["profiles"]["ABS"]["flow_test"]["nozzle"] == 0.6
    # an Orca file for that nozzle comes first when there is one
    six = (gdir / "part_06.gcode")
    six.write_text(open(FIX).read().replace("; nozzle_diameter = 0.4", "; nozzle_diameter = 0.6")
                   .replace("; top_surface_line_width = 0.4", "; top_surface_line_width = 0.62"))
    os.utime(str(gdir / "part_ABS.gcode"), (2e9, 2e9))      # the 0.4 one is newer
    printer.gcode.responses.clear()
    mod.cmd_INDX_FLOW_RATIO_TEST(FakeGcmd(printer, {"FILAMENT": "ABS"}))
    assert "part_06.gcode" in "\n".join(printer.gcode.responses)
    assert ";WIDTH:0.620" in (gdir / "indx_flow_ratio_ABS.gcode").read_text()
