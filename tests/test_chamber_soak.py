"""indx_chamber_soak: the wait for the enclosure air, on a simulated clock."""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "klipper_extras"))

from fake_klippy import CmdError, FakeConfig, FakeGcmd  # noqa: E402
import indx_chamber_soak as cs  # noqa: E402


class SimReactor:
    def __init__(self, world):
        self.t = 1000.0
        self.world = world

    def monotonic(self):
        return self.t

    def pause(self, waketime):
        self.t = max(self.t, waketime)
        self.world.tick(self.t)
        return self.t


class Obj:
    def __init__(self, status):
        self.status = status

    def get_status(self, eventtime):
        return self.status


class Chamber:
    """First-order warm-up from start towards ceiling, time constant tau (s)."""
    def __init__(self, start=24.0, ceiling=55.0, tau=900.0):
        self.start, self.ceiling, self.tau = start, ceiling, tau
        self.t0 = 1000.0
        self.temp = start

    def at(self, t):
        return self.ceiling - (self.ceiling - self.start) * math.exp(-(t - self.t0) / self.tau)

    def get_temp(self, eventtime):
        return self.temp, 0.0


class Gcode:
    def __init__(self):
        self.ran, self.responses, self.commands = [], [], {}

    def register_command(self, name, func, desc=None):
        self.commands[name] = func

    def run_script_from_command(self, script):
        self.ran.append(script)


class World:
    def __init__(self, tmp_path, chamber, material="ABS", bed=110.0):
        self.chamber = chamber
        self.reactor = SimReactor(self)
        self.gcode = Gcode()
        self.sd = Obj({})
        self.sd.must_pause_work = False
        self.on_tick = None
        self.objects = {
            "gcode": self.gcode,
            "temperature_sensor chamber": chamber,
            "heater_bed": Obj({"target": bed, "temperature": bed}),
            "indx_auto_pa": Obj({"loaded": {"tool": 0, "material": material} if material else {}}),
            "virtual_sdcard": self.sd,
        }
        self.config_dir = str(tmp_path)
        self.handlers = {}

    def tick(self, t):
        self.chamber.temp = self.chamber.at(t)
        if self.on_tick:
            self.on_tick(t)

    # printer API
    def get_reactor(self):
        return self.reactor

    def lookup_object(self, name, default=None):
        return self.objects.get(name, default)

    def register_event_handler(self, event, cb):
        self.handlers[event] = cb

    def get_start_args(self):
        return {"config_file": self.config_dir + "/printer.cfg"}

    def is_shutdown(self):
        return False


class Gcmd(FakeGcmd):
    def respond_info(self, msg, log=True):
        self.printer.gcode.responses.append(msg)


def make(tmp_path, chamber=None, values=None, **kw):
    w = World(tmp_path, chamber or Chamber(), **kw)
    vals = {"sensor": "temperature_sensor chamber"}
    vals.update(values or {})
    mod = cs.IndxChamberSoak(FakeConfig(w, vals))
    w.handlers["klippy:connect"]()
    return w, mod


def run(w, mod, **params):
    mod.cmd_SOAK(Gcmd(w, params))
    return "\n".join(w.gcode.responses)


def test_targets_parse_and_match():
    t = cs.parse_targets("ABS:45, asa=47\nPC:50")
    assert t == {"ABS": 45.0, "ASA": 47.0, "PC": 50.0}
    assert cs.target_for("ABS", t) == ("ABS", 45.0)
    assert cs.target_for("ABS_CF", t) == ("ABS", 45.0)     # longest prefix
    assert cs.target_for("PLA", t) == (None, None)
    with pytest.raises(ValueError):
        cs.parse_targets("ABS 45")


def test_tracker_rate_eta_plateau():
    tr = cs.SoakTracker(45.0, timeout_s=0, plateau=0.3, plateau_s=300)
    for s in range(0, 181):
        tr.add(s, 30.0 + s / 60.0)          # +1 C/min
    assert abs(tr.rate() - 1.0) < 1e-6
    assert abs(tr.eta_min() - 12.0) < 0.1   # 45 - 33 at 1 C/min
    flat = cs.SoakTracker(45.0, plateau=0.3, plateau_s=300)
    end = None
    for s in range(0, 400):
        end = flat.add(s, 40.0 + 0.0005 * s) or end
        if end:
            break
    assert end == "plateau" and s == 300


def test_waits_until_the_chamber_is_warm(tmp_path):
    w, mod = make(tmp_path)
    out = run(w, mod)
    assert "attente de 45 °C pour ABS" in out
    assert "Enceinte à 45" in out and "on y va" in out
    assert mod.last["result"] == "reached" and mod.last["end"] >= 45.0
    # 24 -> 45 C towards 55 C with tau 15 min: 15 x ln(31 / 10) = 17 min
    assert 16.5 < mod.last["minutes"] < 17.5
    assert "°C/min" in out and "encore ~" in out          # progress lines
    assert mod.get_status(0)["active"] is False


def test_no_wait_for_pla_or_a_warm_chamber(tmp_path):
    w, mod = make(tmp_path, material="PLA")
    assert "pas d'attente pour PLA" in run(w, mod)
    w, mod = make(tmp_path, chamber=Chamber(start=48.0))
    assert "pas d'attente" in run(w, mod)
    assert mod.last["result"] == "reached" and mod.last["minutes"] == 0.0


def test_material_and_target_from_the_command(tmp_path):
    w, mod = make(tmp_path, material=None)
    out = run(w, mod, MATERIAL="asa", TARGET=30)
    assert "attente de 30 °C pour asa" in out and mod.last["result"] == "reached"


def test_plateau_ends_the_wait(tmp_path):
    w, mod = make(tmp_path, chamber=Chamber(ceiling=41.0, tau=300.0))
    out = run(w, mod)
    assert mod.last["result"] == "plateau"
    assert "ne monte plus" in out and "portes fermées" in out


def test_timeout_continue_or_stop(tmp_path):
    slow = dict(ceiling=80.0, tau=20000.0)
    w, mod = make(tmp_path, chamber=Chamber(**slow), values={"timeout": 10})
    out = run(w, mod)
    assert mod.last["result"] == "timeout" and "Limite de 10 min" in out
    w, mod = make(tmp_path, chamber=Chamber(**slow), values={"timeout": 10, "on_timeout": "stop"})
    with pytest.raises(CmdError, match="Limite de 10 min"):
        run(w, mod)


def test_skip_file_and_cancel(tmp_path):
    w, mod = make(tmp_path)
    skip = os.path.join(str(tmp_path), "indx_auto_pa", cs.SKIP_FILE)
    os.makedirs(os.path.dirname(skip))

    def press(t):
        if t > 1000.0 + 120.0 and not os.path.exists(skip) and mod.state.get("active"):
            open(skip, "w").close()
    w.on_tick = press
    out = run(w, mod)
    assert mod.last["result"] == "skipped" and "Attente passée" in out
    assert not os.path.exists(skip)                       # cleared for the next print
    w, mod = make(tmp_path)

    def cancel(t):
        if t > 1000.0 + 60.0:
            w.sd.must_pause_work = True
    w.on_tick = cancel
    with pytest.raises(CmdError, match="annulée"):
        run(w, mod)
    assert mod.last["result"] == "cancelled"


def test_fan_while_waiting_and_cold_bed_warning(tmp_path):
    w, mod = make(tmp_path, values={"fan": 40}, bed=0.0)
    out = run(w, mod, TIMEOUT=2)
    assert w.gcode.ran[0] == "M106 S102" and w.gcode.ran[-1] == "M107"
    assert "plateau éteint" in out


def test_missing_sensor(tmp_path):
    w, mod = make(tmp_path)
    mod.sensor = None
    with pytest.raises(CmdError, match="introuvable"):
        run(w, mod)


def test_bad_config(tmp_path):
    w = World(tmp_path, Chamber())
    with pytest.raises(CmdError):
        cs.IndxChamberSoak(FakeConfig(w, {"sensor": "x", "targets": "ABS"}))
    with pytest.raises(CmdError):
        cs.IndxChamberSoak(FakeConfig(w, {"sensor": "x", "on_timeout": "later"}))
