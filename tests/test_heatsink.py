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


class FakeHeater:
    def __init__(self):
        self.temp, self.target = 25.0, 0.0

    def get_temp(self, eventtime):
        return self.temp, self.target


class FakeStepper:
    def __init__(self):
        self.on = False

    def is_motor_enabled(self):
        return self.on


class FakeToolboard:
    def __init__(self):
        self.shutdown = None
        toolboard = self

        class P:
            def invoke_shutdown(self, msg):
                toolboard.shutdown = msg

            def get_reactor(self):
                class R:
                    NEVER = 1e99
                return R()
        self.printer = P()


class IndxHeatsinkFan:          # the name the plugin looks for
    def __init__(self):
        self.fan = FakeFan()
        self.is_active = False
        self.active_stopped_count = 0
        self.heaters = [FakeHeater()]
        self.steppers = [FakeStepper()]
        self.toolboard = FakeToolboard()

    def check_event(self, eventtime):   # Kalico's, with 40 C
        raise AssertionError("Kalico's own check should be replaced")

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


def test_on_temp_moves_the_threshold(tmp_path):
    printer, hs, mod = _setup(tmp_path, {"speed": 0.8, "on_temp": 50})
    printer.handlers["klippy:connect"]()
    h = hs.heaters[0]
    h.temp = 45.0                       # Kalico: on at 40 C
    hs.check_event(0.0)
    assert not hs.is_active
    h.temp = 50.0
    hs.check_event(1.0)
    assert hs.is_active and hs.fan.calls[-1] == ("set_speed", 0.8)
    h.temp = 30.0
    hs.check_event(2.0)
    assert not hs.is_active and hs.fan.calls[-1] == ("set_speed", 0.0)
    # Kalico's other rules stay: a target or an enabled extruder motor
    h.target = 200.0
    hs.check_event(3.0)
    assert hs.is_active
    h.target = 0.0
    hs.steppers[0].on = True
    hs.check_event(4.0)
    assert hs.is_active
    # live change
    hs.steppers[0].on = False
    mod.cmd_SET_INDX_HEATSINK_SPEED(FakeGcmd(printer, {"ON_TEMP": 28}))
    hs.check_event(5.0)
    assert hs.is_active                 # 30 C >= 28 C
    assert "démarre à 28" in printer.gcode.responses[-1]


def test_blocked_fan_still_shuts_down(tmp_path):
    printer, hs, mod = _setup(tmp_path, {"on_temp": 45})
    printer.handlers["klippy:connect"]()
    hs.heaters[0].target = 200.0
    hs.fan.get_status = lambda e: {"rpm": 0.0, "speed": 1.0}
    for i in range(7):
        hs.check_event(float(i))
    assert hs.toolboard.shutdown == "INDX Heatsink fan block detected"


def test_without_on_temp_kalicos_check_is_kept(tmp_path):
    printer, hs, mod = _setup(tmp_path, {"speed": 0.7})
    printer.handlers["klippy:connect"]()
    assert "check_event" not in vars(hs)
    with pytest.raises(CmdError):
        mod.cmd_SET_INDX_HEATSINK_SPEED(FakeGcmd(printer, {"ON_TEMP": 45}))


class FakeBoard:
    def __init__(self):
        self.temperature = 45.0

    def get_status(self, eventtime):
        return {"temperature": self.temperature}


def _setup_board(tmp_path, values):
    printer, hs, mod = _setup(tmp_path, values)
    board = FakeBoard()
    printer.objects["temperature_sensor indx_board"] = board
    printer.gcode.respond_raw = lambda msg: printer.gcode.responses.append(msg)
    printer.handlers["klippy:connect"]()
    return printer, hs, mod, board


def test_board_guard_lifts_the_cap(tmp_path):
    printer, hs, mod, board = _setup_board(tmp_path, {"speed": 0.5})
    hs.check(True)
    assert hs.fan.calls[-1] == ("set_speed", 0.5)
    board.temperature = 72.0
    mod._board_check(0.0)
    assert hs.fan.calls[-1] == ("set_speed", 1.0)
    assert "carte de la tête à 72" in printer.gcode.responses[-1]
    # Kalico turning it off while the board is hot: stays at full speed
    hs.check(False)
    assert hs.fan.calls[-1] == ("set_speed", 1.0)
    board.temperature = 66.0            # inside the 5 C band: still boosted
    mod._board_check(2.0)
    assert "boosted" in mod.get_status(0) and mod.get_status(0)["boosted"]
    board.temperature = 64.0
    mod._board_check(4.0)
    assert hs.fan.calls[-1] == ("set_speed", 0.0)   # Kalico had it off
    assert not mod.get_status(0)["boosted"]


def test_board_guard_back_to_the_cap_when_on(tmp_path):
    printer, hs, mod, board = _setup_board(tmp_path, {"speed": 0.6})
    hs.check(True)
    board.temperature = 80.0
    mod._board_check(0.0)
    board.temperature = 50.0
    mod._board_check(2.0)
    assert hs.fan.calls[-1] == ("set_speed", 0.6)   # wrapped: 1.0 capped again


def test_board_guard_idle_head_in_hot_enclosure(tmp_path):
    printer, hs, mod, board = _setup_board(tmp_path, {"speed": 0.5})
    assert not hs.is_active
    board.temperature = 75.0
    mod._board_check(0.0)
    assert hs.fan.calls[-1] == ("set_speed", 1.0)
    mod.cmd_SET_INDX_HEATSINK_SPEED(FakeGcmd(printer, {}))
    assert "PLEIN RÉGIME" in printer.gcode.responses[-1] and "carte à 75" in printer.gcode.responses[-1]


def test_board_guard_off(tmp_path):
    printer, hs, mod, board = _setup_board(tmp_path, {"speed": 0.5, "board_temp": 0})
    board.temperature = 90.0
    mod._board_check(0.0)
    assert not hs.fan.calls
