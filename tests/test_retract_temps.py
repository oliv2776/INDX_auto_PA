"""INDX_RETRACT_TEST and INDX_FLOW_TEMPS on the fake Klippy."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "klipper_extras"))

from fake_klippy import FakeConfig, FakeGcmd, FakePrinter  # noqa: E402
import indx_auto_pa  # noqa: E402
from indx_auto_pa import retract as rt  # noqa: E402


def _setup(tmp_path, sim_kw):
    printer = FakePrinter(str(tmp_path), sim_kw, 0)
    mod = indx_auto_pa.load_config(FakeConfig(printer, {}))
    printer.handlers["klippy:ready"]()
    return printer, mod


@pytest.mark.parametrize("tau,lo,hi", [(0.15, 0.4, 0.8), (0.3, 0.8, 1.6)])
def test_retract_finds_the_length_that_relieves_the_pressure(tmp_path, tau, lo, hi):
    printer, mod = _setup(tmp_path, {"retract": True, "tau": tau})
    res, meta, rid = mod.cmd_INDX_RETRACT_TEST(FakeGcmd(printer, {
        "TEMP": 245, "FILAMENT": "ABS", "FLOW": 10}))
    # steady x = feed * tau: 4.16 mm/s * tau
    assert res.sign < 0                       # the INDX reads extrusion as a drop
    assert res.recommended is not None and lo <= res.recommended <= hi, \
        [(c.length, round(c.residual_pct, 1)) for c in res.cycles]
    zero = res.cycles[0]
    assert zero.length == 0 and zero.residual_pct > 10
    out = "\n".join(printer.gcode.responses)
    assert "rétraction conseillée" in out and "Profil ABS : rétraction" in out
    prof = mod.profiles.get("ABS")
    assert prof["retract"]["length"] == res.recommended
    data = json.load(open(os.path.join(mod.results_dir, rid + ".json")))
    assert data["kind"] == "retract" and len(data["cycles"]) == 9
    assert "rétraction %.2f mm" % res.recommended in mod._profile_line(prof)
    # the extruder got back every retraction
    log = [l for l in printer.gcode.log if l.startswith("G1 E-")]
    assert len(log) == 8


def test_retract_above_range(tmp_path):
    printer, mod = _setup(tmp_path, {"retract": True, "tau": 0.6})
    res, _, _ = mod.cmd_INDX_RETRACT_TEST(FakeGcmd(printer, {
        "TEMP": 245, "FILAMENT": "ABS", "LENGTHS": "0,0.2,0.4,0.6"}))
    assert res.recommended is None and res.above_range
    assert not (mod.profiles.get("ABS") or {}).get("retract")


def test_choose_temp():
    rows = [{"temp": 235, "max_flow": 18.0, "above_range": False},
            {"temp": 245, "max_flow": 24.0, "above_range": False},
            {"temp": 255, "max_flow": 25.5, "above_range": False},
            {"temp": 265, "error": "x"}]
    r, why = indx_auto_pa.choose_temp(rows)
    assert r["temp"] == 245                   # 24 >= 0.9 * 25.5
    r, _ = indx_auto_pa.choose_temp(rows, target=20)
    assert r["temp"] == 245
    r, why = indx_auto_pa.choose_temp(rows, target=30)
    assert r["temp"] == 255 and "aucune" in why


def test_flow_temps_runs_one_sweep_per_temperature(tmp_path):
    printer, mod = _setup(tmp_path, {"flow": True})
    seen = []
    real = mod.cmd_INDX_MAX_FLOW

    def spy(gcmd):
        seen.append(gcmd.get_float("TEMP", None))
        assert gcmd.get_int("SAVE_PROFILE", 1) == 0
        res, meta, rid = real(gcmd)
        # make the melt limit grow with the temperature
        res.recommended_max_flow = 10.0 + (meta["temp"] - 230.0)
        res.above_range = False
        return res, meta, rid
    mod.cmd_INDX_MAX_FLOW = spy
    mod.cmd_INDX_FLOW_TEMPS(FakeGcmd(printer, {
        "FILAMENT": "ABS", "TEMPS": "250,240,245", "TARGET": 24, "MIN": 5, "MAX": 25,
        "STEP": 2}))
    assert seen == [240.0, 245.0, 250.0]      # low to high
    out = "\n".join(printer.gcode.responses)
    assert "=> 245 °C" in out
    prof = mod.profiles.get("ABS")
    assert prof["temp"] == 245 and prof["temps"]["chosen"] == 245
    assert prof["flow"]["max_flow"] == 25.0 and prof["flow"]["temp"] == 245
    assert len(prof["temps"]["rows"]) == 3
    # one report for the series
    sid = prof["temps"]["result"]
    assert sid.startswith("temps_ABS_") and "Rapport de la série" in out
    base = os.path.join(mod.results_dir, sid)
    data = json.load(open(base + ".json"))
    assert data["kind"] == "flow_temps" and data["temps"] == [240.0, 245.0, 250.0]
    assert data["chosen"] == 245 and data["applied"] == 245
    assert [p["key"] for p in data["proposals"]] == ["flow", "balance", "quality"]
    assert [p["temp"] for p in data["proposals"]] == [250.0, 250.0, 245.0]   # TARGET=24
    assert all(len(r["levels"]["flow"]) == len(r["levels"]["force_mean"]) > 5 for r in data["rows"])
    csv = open(base + ".csv").read().splitlines()
    assert csv[0].startswith("temp_c;flow_mm3s") and len(csv) > 3 * 6
    page = open(base + ".html", encoding="utf-8").read()
    assert "Propositions" in page and "Débit max · Compromis" in page and page.count("<svg") >= 3
    assert "Propositions :" in out and "Débit max : 250 °C" in out
    # another proposal into the profile
    mod.cmd_INDX_FLOW_TEMPS_USE(FakeGcmd(printer, {"ID": sid, "TEMP": 250}))
    prof = mod.profiles.get("ABS")
    assert prof["temp"] == 250 and prof["temps"]["chosen"] == 250
    assert prof["flow"]["max_flow"] == 30.0 and prof["flow"]["temp"] == 250
    assert json.load(open(base + ".json"))["applied"] == 250
    with pytest.raises(Exception):
        mod.cmd_INDX_FLOW_TEMPS_USE(FakeGcmd(printer, {"ID": sid, "TEMP": 260}))
    with pytest.raises(Exception):
        mod.cmd_INDX_FLOW_TEMPS_USE(FakeGcmd(printer, {"ID": "../x_20260101-000000", "TEMP": 250}))


def test_propose_temps():
    rows = [{"temp": 235, "max_flow": 18.0, "above_range": False},
            {"temp": 240, "max_flow": 21.0, "above_range": False},
            {"temp": 245, "max_flow": 24.0, "above_range": False},
            {"temp": 255, "max_flow": 25.5, "above_range": False},
            {"temp": 265, "error": "x"}]
    pr = {p["key"]: p["temp"] for p in indx_auto_pa.propose_temps(rows)}
    assert pr == {"flow": 255, "balance": 245, "quality": 240}     # 21 >= 0.8 * 25.5
    pr = {p["key"]: p for p in indx_auto_pa.propose_temps(rows, target=20)}
    assert pr["quality"]["temp"] == 240
    pr = {p["key"]: p for p in indx_auto_pa.propose_temps(rows, target=30)}
    assert pr["quality"]["temp"] is None and "aucune" in pr["quality"]["why"]
    # a tie on the flow: the coolest; a flow above the range comes first
    rows[2]["max_flow"] = 25.5
    assert indx_auto_pa.propose_temps(rows)[0]["temp"] == 245
    rows[0]["above_range"] = True
    assert indx_auto_pa.propose_temps(rows)[0]["temp"] == 235
    assert indx_auto_pa.propose_temps([{"temp": 240, "error": "x"}]) == []
    from indx_auto_pa import report as rp
    assert rp.PROPOSAL_LABELS == indx_auto_pa.PROPOSAL_LABELS
    g = rp.group_proposals([{"key": "flow", "temp": 250, "why": "a"}, {"key": "balance", "temp": 245, "why": "b"},
                            {"key": "quality", "temp": 245, "why": "c"}])
    assert [x["keys"] for x in g] == [["flow"], ["balance", "quality"]] and g[1]["why"] == "b ; c"


def test_series_drops_the_level_of_a_heater_stop():
    row = {"stopped": "chauffe coupée", "cut_flow": None,
           "levels": {"flow": [5, 6.5, 8], "used": [True, True, True]}}
    indx_auto_pa._mark_stop(row)
    assert row["levels"]["used"] == [True, True, False] and row["cut_flow"] == 8


def test_flow_temps_needs_temperatures(tmp_path):
    printer, mod = _setup(tmp_path, {"flow": True})
    with pytest.raises(Exception):
        mod.cmd_INDX_FLOW_TEMPS(FakeGcmd(printer, {"FILAMENT": "XYZ", "TEMPS": "240"}))


def test_flow_temps_stays_in_the_manufacturer_range(tmp_path):
    printer, mod = _setup(tmp_path, {"flow": True})
    mod.profiles.set_brand("SUNLU_ABS", material="ABS", brand="SUNLU", product="ABS",
                           temp_min=230.0, temp_max=250.0)
    mod.profiles.edit("SUNLU_ABS", temp=245.0)
    mod.cmd_INDX_FLOW_TEMPS(FakeGcmd(printer, {"FILAMENT": "SUNLU_ABS"}))
    out = "\n".join(printer.gcode.responses)
    assert "plage du fabricant (230-250 °C)" in out
    assert "débit max à 235, 240, 245, 250 °C" in out          # 255 dropped
    # measuring outside the range says so
    printer.gcode.responses.clear()
    mod._resolve_filament(FakeGcmd(printer, {"FILAMENT": "SUNLU_ABS", "TEMP": 262}), "X")
    assert "262 °C est au-dessus de la plage de SUNLU ABS (230-250 °C)" in printer.gcode.responses[-1]
