"""INDX_AUTO_PA_CHECK: Orca's settings in a G-code or a preset, against the
profile's measurements."""
import json
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "klipper_extras"))

from fake_klippy import CmdError, FakeConfig, FakeGcmd, FakePrinter, FakeStatusObj  # noqa: E402
import indx_auto_pa  # noqa: E402
from indx_auto_pa import slicer as sl  # noqa: E402

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "orca_sunlu_pla.gcode")


class FakeSd:
    def __init__(self, folder):
        self.sdcard_dirname = folder
        self.file_path = None

    def get_status(self, eventtime):
        return {"file_path": self.file_path}


def _setup(tmp_path):
    gdir = tmp_path / "gcodes"
    gdir.mkdir()
    shutil.copy(FIX, gdir / "pla.gcode")
    printer = FakePrinter(str(tmp_path / "config"), {}, 0)
    os.makedirs(str(tmp_path / "config"), exist_ok=True)
    sd = FakeSd(str(gdir))
    printer.objects["virtual_sdcard"] = sd
    mod = indx_auto_pa.load_config(FakeConfig(printer, {}))
    printer.handlers["klippy:ready"]()
    mod.profiles.edit("SUNLU_PLA+", material="PLA", temp=215.0, k=0.045, max_flow=18.0)
    mod.profiles.record_flow("SUNLU_PLA+", 17.0, temp=215.0, limit=20.0)
    mod.profiles.record_retract("SUNLU_PLA+", 0.6, speed=35)
    mod.profiles.set_brand("SUNLU_PLA+", brand="SUNLU", product="PLA+", temp_min=205.0, temp_max=235.0)
    return printer, mod, sd, gdir


def test_reads_the_config_block():
    info = sl.read_gcode(FIX)
    s = info["settings"]
    assert info["slicer"] == "OrcaSlicer 2.5.3" and info["block"]
    assert sl.value(s, "filament_settings_id") == "SUNLU_PLA+ INDX Auto PA"
    assert sl.number(s, "pressure_advance") == 0.03
    assert s["inherits_group"] == ["0.20mm Standard @Voron", "Generic PLA @System", ""]
    assert sl._split("0.03,0.045") == ["0.03", "0.045"] and sl._split("15%") == ["15%"]


def test_compare_rows():
    s = sl.read_gcode(FIX)["settings"]
    prof = {"name": "SUNLU_PLA+", "temp": 215, "pa": {"k": 0.045},
            "flow": {"max_flow": 17.0, "limit": 20.0}, "retract": {"length": 0.6},
            "brand": {"brand": "SUNLU", "product": "PLA+", "temp_min": 205, "temp_max": 235}}
    rows = {r["key"]: r for r in sl.compare(s, prof)}
    assert rows["nozzle_temperature"]["state"] == "diff" and rows["nozzle_temperature"]["orca"] == 245
    assert rows["pressure_advance"]["state"] == "diff" and "0.0450" in rows["pressure_advance"]["advice"]
    assert rows["filament_max_volumetric_speed"]["state"] == "high"        # 30 > 0.7 x 20 = 14
    assert rows["filament_max_volumetric_speed"]["measured"] == 14
    assert rows["retraction_length"]["state"] == "diff"
    assert rows["nozzle_temperature_range"]["state"] == "range"
    # within tolerance: ok
    prof.update(temp=246, pa={"k": 0.031}, retract={"length": 0.75}, brand={})
    rows = {r["key"]: r for r in sl.compare(s, prof)}
    assert all(rows[k]["state"] == "ok" for k in ("nozzle_temperature", "pressure_advance",
                                                  "retraction_length"))
    # pressure advance off in Orca
    s2 = dict(s, enable_pressure_advance=["0"])
    assert {r["key"]: r for r in sl.compare(s2, prof)}["enable_pressure_advance"]["state"] == "diff"


def test_orca_max_vol_same_rule_as_the_page():
    assert sl.orca_max_vol({"max_flow": 30.2, "limit": 35.5}) == 25
    assert sl.orca_max_vol({"max_flow": 18, "source": "manuel"}) == 18
    assert sl.orca_max_vol({"max_flow": 20}) == 16
    assert sl.orca_max_vol(None) is None


def test_check_command_file_and_profile_match(tmp_path):
    printer, mod, sd, gdir = _setup(tmp_path)
    mod.cmd_INDX_AUTO_PA_CHECK(FakeGcmd(printer, {"FILE": "pla.gcode"}))
    out = printer.gcode.responses[-1]
    assert "profil filament Orca « SUNLU_PLA+ INDX Auto PA » (OrcaSlicer 2.5.3)" in out
    assert "Comparé au profil Auto PA SUNLU_PLA+ (profil Orca" in out
    assert "À CHANGER Pressure advance K : Orca 0.03, mesuré 0.045" in out
    assert "bouton Orca du profil SUNLU_PLA+" in out
    st = mod.get_status(0)["last_check"]
    assert st["file"] == "pla.gcode" and st["differences"] == 5 and st["printer_profile"]
    # the file being printed, and STOP=1
    sd.file_path = str(gdir / "pla.gcode")
    with pytest.raises(CmdError, match="impression arrêtée"):
        mod.cmd_INDX_AUTO_PA_CHECK(FakeGcmd(printer, {"STOP": 1}))
    # QUIET=1 says nothing when all is fine
    n = len(printer.gcode.responses)
    mod.profiles.edit("SUNLU_PLA+", temp=245.0, k=0.03)
    mod.profiles.record_flow("SUNLU_PLA+", 40.0, limit=45.0)
    mod.profiles.record_retract("SUNLU_PLA+", 0.8)
    mod.profiles.set_brand("SUNLU_PLA+", temp_max=250.0)
    mod.cmd_INDX_AUTO_PA_CHECK(FakeGcmd(printer, {"QUIET": 1}))
    assert len(printer.gcode.responses) == n and mod.get_status(0)["last_check"]["differences"] == 0


def test_check_a_preset_and_paths(tmp_path):
    printer, mod, sd, gdir = _setup(tmp_path)
    os.makedirs(os.path.join(mod.results_dir, "orca"))
    preset = {"name": "Mon PLA SUNLU", "from": "User", "inherits": "SUNLU PLA+ @System",
              "filament_type": ["PLA"], "nozzle_temperature": ["215"], "pressure_advance": ["0.045"],
              "filament_retraction_length": ["0.6"]}
    json.dump(preset, open(os.path.join(mod.results_dir, "orca", "mon.json"), "w"))
    mod.cmd_INDX_AUTO_PA_CHECK(FakeGcmd(printer, {"FILE": "orca/mon.json", "FILAMENT": "SUNLU_PLA+"}))
    st = mod.get_status(0)["last_check"]
    assert st["kind"] == "preset" and st["orca_profile"] == "Mon PLA SUNLU"
    assert {r["key"]: r["state"] for r in st["rows"]} == {
        "nozzle_temperature": "ok", "pressure_advance": "ok", "retraction_length": "ok"}
    # nothing outside the two folders
    with pytest.raises(CmdError, match="introuvable"):
        mod.cmd_INDX_AUTO_PA_CHECK(FakeGcmd(printer, {"FILE": "../config/printer.cfg"}))
    with pytest.raises(CmdError, match="pas de fichier en impression"):
        mod.cmd_INDX_AUTO_PA_CHECK(FakeGcmd(printer, {}))


def test_file_sliced_for_another_material(tmp_path):
    printer, mod, sd, gdir = _setup(tmp_path)
    printer.objects["save_variables"].status["variables"]["t0_material"] = "ABS"
    mod.profiles.edit("ABS", material="ABS", temp=255.0, k=0.03)
    mod.cmd_INDX_AUTO_PA_CHECK(FakeGcmd(printer, {"FILE": "pla.gcode"}))
    st = mod.get_status(0)["last_check"]
    assert st["profile"] == "SUNLU_PLA+"                 # named in the Orca profile
    rows = {r["key"]: r for r in st["rows"]}
    assert rows["filament_type"]["state"] == "diff" and "l'outil a du ABS" in rows["filament_type"]["advice"]
    assert sl.same_material("ABS_CF", "ABS") and sl.same_material("PETG", "PET")
    assert not sl.same_material("ABS", "PLA") and sl.same_material(None, "PLA")


def test_preset_type_from_its_parent(tmp_path):
    p = tmp_path / "x.json"
    p.write_text(json.dumps({"name": "Mon noir", "inherits": "Generic PETG @System"}))
    assert sl.value(sl.read_preset(str(p))["settings"], "filament_type") == "PETG"
    p.write_text(json.dumps({"name": "Polymaker PLA Pro perso", "inherits": ""}))
    assert sl.value(sl.read_preset(str(p))["settings"], "filament_type") == "PLA"
    assert sl.guess_type("SUNLU PLA+ 2.0 @System") == "PLA" and sl.guess_type("Mon truc") is None


def test_flow_ratio_compared(tmp_path):
    s = {"filament_flow_ratio": ["0.95"]}
    rows = sl.compare(s, {"flow_ratio": {"value": 0.973}})
    assert rows[0]["key"] == "filament_flow_ratio" and rows[0]["state"] == "diff"
    assert "0.973" in rows[0]["advice"]
    assert sl.compare(s, {"flow_ratio": {"value": 0.953}})[0]["state"] == "ok"
