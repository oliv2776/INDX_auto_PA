"""indx_heatsink_speed against a stand-in for Kalico's IndxHeatsinkFan
(klippy/extras/indx/heatsink_fan.py): same class name, same calls."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "klipper_extras"))

from fake_klippy import CmdError, FakeConfig, FakeGcmd, FakePrinter  # noqa: E402
import indx_heatsink_speed as hsp  # noqa: E402


class FakeFan:
    def __init__(self):
        self.calls = []

    def set_speed(self, value, print_time=None):
        self.calls.append(("set_speed", value))

    def set_speed_from_command(self, value):
        self.calls.append(("from_command", value))

    def get_status(self, eventtime):
        last = self.calls[-1][1] if self.calls else 0.0
        return {"speed": last, "rpm": 19272.0 * last}


class IndxHeatsinkFan:          # the name the plugin looks for
    def __init__(self):
        self.fan = FakeFan()
        self.is_active = False

    def get_status(self, eventtime):
        return self.fan.get_status(eventtime)

    def check(self, activate):  # Kalico's on/off transitions
        if not self.is_active and activate:
            self.is_active = True
            self.fan.set_speed(1.0)
        elif self.is_active and not activate:
            self.is_active = False
            self.fan.set_speed(0.0)


def _setup(tmp_path, values, with_fan=True):
    printer = FakePrinter(str(tmp_path), {}, 0)
    hs = IndxHeatsinkFan()
    if with_fan:
        printer.objects["heater_fan indx_heatsink"] = hs
    printer.lookup_objects = lambda module=None: [
        (n, o) for n, o in printer.objects.items() if n.startswith(module + " ")]
    printer.config_error = CmdError
    mod = hsp.load_config(FakeConfig(printer, values))
    return printer, hs, mod


def test_caps_kalicos_full_speed(tmp_path):
    printer, hs, mod = _setup(tmp_path, {"speed": 0.7})
    printer.handlers["klippy:connect"]()
    hs.check(True)
    hs.check(False)
    assert hs.fan.calls == [("set_speed", 0.7), ("set_speed", 0.0)]


def test_live_command_and_floor(tmp_path):
    printer, hs, mod = _setup(tmp_path, {"speed": 1.0})
    printer.handlers["klippy:connect"]()
    hs.check(True)
    mod.cmd_SET_INDX_HEATSINK_SPEED(FakeGcmd(printer, {"SPEED": 0.6}))
    assert hs.fan.calls[-1] == ("from_command", 0.6)
    hs.check(False)
    hs.check(True)
    assert hs.fan.calls[-1] == ("set_speed", 0.6)
    assert "60 %" in printer.gcode.responses[-1]


def test_floor_in_config(tmp_path):
    # FakeConfig does not enforce minval: the real Kalico config does. Check
    # the plugin passes the floor to it.
    import inspect
    src = inspect.getsource(hsp.IndxHeatsinkSpeed.__init__)
    assert 'minval=self.min_speed' in src and '"min_speed", 0.4' in src


def test_no_indx_fan_is_a_config_error(tmp_path):
    printer, hs, mod = _setup(tmp_path, {"speed": 0.7}, with_fan=False)
    with pytest.raises(CmdError):
        printer.handlers["klippy:connect"]()
