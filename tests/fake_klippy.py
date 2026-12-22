"""A small stand-in for Kalico's Klippy, enough to run indx_auto_pa's
INDX_AUTO_PA end to end: G-code moves advance a print clock, lookahead
callbacks get the print time, the load cell returns the simulated force
of the extrusion actually queued."""
from __future__ import annotations

import math
import re
import time



class CmdError(Exception):
    pass


class FakeReactor:
    NOW = 0.0
    NEVER = 9999999999999999.0

    def __init__(self):
        self.timers = []

    def register_timer(self, cb, waketime=0.0):
        self.timers.append(cb)
        return cb

    def unregister_timer(self, timer):
        self.timers.remove(timer)

    def monotonic(self):
        return time.monotonic()

    def pause(self, waketime):
        time.sleep(max(0.0, min(0.05, waketime - time.monotonic())))
        return time.monotonic()


class FakeExtruderStepper:
    def __init__(self, th):
        self.th = th
        self.pressure_advance = 0.0
        self.pressure_advance_smooth_time = 0.04
        self.zero_to_on_while_moving = 0

    def _set_pressure_advance(self, pa, st):
        if not self.pressure_advance and pa and self.th.moving_until > self.th.print_time - 1e-9 \
                and self.th.print_time - self.th.last_e_time < 0.5 * st:
            self.zero_to_on_while_moving += 1
        self.pressure_advance = pa
        self.pressure_advance_smooth_time = st
        self.th.pa_changes.append((self.th.print_time, pa))


class FakeExtruder:
    def __init__(self, th, cross_section=50.0):
        self.filament_area = math.pi * 0.875 ** 2
        self.max_extrude_ratio = cross_section / self.filament_area
        self.extruder_stepper = FakeExtruderStepper(th)
        self.temp = 25.0
        self.target = 0.0
        self.power = 0.4
        self.max_e_velocity = 50.0
        self.max_e_dist = 150.0
        self.model_k = None            # C per mm3/s: a fake INDX heater model
        self.th_legs = lambda: th.legs

    def get_status(self, eventtime):
        return {"temperature": self.temp, "target": self.target,
                "can_extrude": self.temp >= 170.0,
                "pressure_advance": self.extruder_stepper.pressure_advance,
                "smooth_time": self.extruder_stepper.pressure_advance_smooth_time}

    def get_name(self):
        return "extruder"

    def get_heater(self):
        ext = self

        class _TM:
            # Kalico's INDX heater model: runs model_k C ahead per mm3/s of
            # the last extrusion (a filament term too small for this filament)
            def is_valid(self):
                return True

            @property
            def temperature(self):
                legs = [l for l in ext.th_legs() if len(l) == 3]
                flow = legs[-1][2] * ext.filament_area if legs else 0.0
                return ext.temp + ext.model_k * flow

        class _IH:
            max_model_error = 50.0
            thermal_model = _TM()

        class _C:
            indx_heater = _IH()

        class _H:
            control = _C() if ext.model_k is not None else None

            def get_status(self, eventtime):
                return {"temperature": ext.temp, "target": ext.target, "power": ext.power}

            def get_temp(self, eventtime):
                return ext.temp, ext.target
        return _H()


class FakeToolhead:
    def __init__(self):
        self.print_time = 1.0
        self.pos = [10.0, 10.0, 5.0, 0.0]
        self.homed = ""
        self.max_accel = 3200.0
        self.legs = []
        self.pa_changes = [(0.0, 0.0)]
        self.moving_until = 0.0
        self.last_e_time = -10.0
        self.extruder = FakeExtruder(self)

    def get_last_move_time(self):
        return self.print_time

    def register_lookahead_callback(self, cb):
        cb(self.print_time)

    def wait_moves(self):
        pass

    def dwell(self, d):
        self.print_time += d

    def get_position(self):
        return list(self.pos)

    def get_extruder(self):
        return self.extruder

    def get_status(self, eventtime):
        return {"homed_axes": self.homed, "max_accel": self.max_accel,
                "axis_minimum": (0.0, 0.0, -5.0, 0.0),
                "axis_maximum": (349.2, 356.1, 270.0, 0.0)}

    def move(self, x, y, z, e, f):
        new = list(self.pos)
        for i, v in enumerate((x, y, z)):
            if v is not None:
                new[i] = v
        d_xy = math.hypot(new[0] - self.pos[0], new[1] - self.pos[1])
        d = d_xy if d_xy > 0 else abs(new[2] - self.pos[2])
        if e and d_xy <= 0:
            if abs(e) > self.extruder.max_e_dist:
                raise CmdError("Extrude only move too long")
            if not self.extruder.get_status(0)["can_extrude"]:
                raise CmdError("Extrude below minimum temp")
            dur = abs(e) / (f / 60.0)
            self.legs.append((self.print_time, self.print_time + dur,
                              math.copysign(f / 60.0, e)))
            self.e_only = True
            self.print_time += dur
            self.moving_until = self.print_time
            self.last_e_time = self.print_time
            return
        if e:
            if e / d_xy > self.extruder.max_extrude_ratio:
                raise CmdError("Move exceeds maximum extrusion")
            if not self.extruder.get_status(0)["can_extrude"]:
                raise CmdError("Extrude below minimum temp")
        dur = d / (f / 60.0) if d > 0 else 0.0
        if e:
            self.legs.append((self.print_time, self.print_time + dur, e / dur))
            self.last_e_time = self.print_time + dur
        self.print_time += dur
        self.moving_until = self.print_time
        self.pos = new


class FakeMcu:
    def __init__(self, th):
        self.th = th

    def estimated_print_time(self, eventtime):
        return self.th.print_time


class FakeCollector:
    def __init__(self, lc):
        self.lc = lc
        self.is_started = False
        self.min_time = 0.0

    def start_collecting(self, min_time=None):
        self.is_started = True
        self.min_time = min_time or 0.0

    def stop_collecting(self):
        self.is_started = False
        return [], 0

    def collect_until(self, t_end):
        th = self.lc.th
        kw = dict(self.lc.sim_kw)
        if kw.pop("retract", False):
            from sim import simulate_retract
            ts, force = simulate_retract(th.legs, t_end + 0.2, th.extruder.filament_area, **kw)
        elif kw.pop("flow", False):
            from sim import simulate_flow
            ts, force = simulate_flow(th.legs, t_end + 0.2, th.extruder.filament_area, **kw)
        else:
            from sim import simulate_timeline
            ts, force = simulate_timeline(th.legs, th.pa_changes, t_end + 0.2, **kw)
        tare = 0
        rows = [[float(t), float(f), int(f * 100), tare] for t, f in zip(ts, force)
                if self.min_time <= t <= t_end]
        self.is_started = False
        # the live clients (the web page's chart) get the same samples
        self.lc.clients = [c for c in self.lc.clients if c({"data": rows})]
        return rows, 0


class FakeLoadCell:
    def __init__(self, th, sim_kw):
        self.th = th
        self.sim_kw = sim_kw
        self.clients = []

    def add_client(self, cb):
        self.clients.append(cb)

    def get_collector(self):
        return FakeCollector(self)


class FakeProbe:
    def __init__(self, lc):
        self._load_cell = lc


class FakeStatusObj:
    def __init__(self, status):
        self.status = status

    def get_status(self, eventtime):
        return self.status


class FakeGcode:
    def __init__(self, printer):
        self.printer = printer
        self.commands = {}
        self.log = []
        self.responses = []

    def register_command(self, name, func, desc=None):
        self.commands[name] = func

    def run_script_from_command(self, script):
        for line in script.splitlines():
            self._run(line.strip())

    def _run(self, line):
        self.log.append(line)
        th = self.printer.toolhead
        words = line.split()
        cmd = words[0].upper()
        params = {}
        for w in words[1:]:
            if "=" in w:
                k, v = w.split("=", 1)
                params[k.upper()] = v
            else:
                params[w[0].upper()] = w[1:]
        if cmd == "G28":
            th.homed = "xyz"
            th.pos = [0.0, 0.0, 0.0, 0.0]
        elif cmd == "G1":
            th.move(*(float(params[a]) if a in params else None for a in "XYZ"),
                    float(params.get("E", 0.0)), float(params.get("F", 6000)))
        elif cmd == "M109":
            th.extruder.target = float(params["S"])
            th.extruder.temp = th.extruder.target
        elif cmd == "M104":
            th.extruder.target = float(params.get("S", 0.0))
            if th.extruder.target <= 0:
                th.extruder.temp = 25.0
        elif cmd == "M106":
            self.printer.fan.status["speed"] = float(params.get("S", 255)) / 255.0
        elif cmd in ("LOAD_FILAMENT", "SET_TOOL_FILAMENT"):
            # INDX Suite: a load measures (MEASURE=1), or sets, the filament's
            # density and heat capacity of the tool
            svv = self.printer.objects["save_variables"].status["variables"]
            t = "t%s_" % params["TOOL"]
            if cmd == "SET_TOOL_FILAMENT":
                svv[t + "fil_density"], svv[t + "fil_hc"] = float(params["DENSITY"]), float(params["HEAT_CAPACITY"])
            else:
                if "TYPE" not in params and "TEMP" not in params:
                    raise CmdError("Provide TYPE=<material> or TEMP=<c>.")
                th.extruder.target = th.extruder.temp = float(params["TEMP"])
                svv[t + "material"], svv[t + "temp"] = params["TYPE"], float(params["TEMP"])
                if params.get("MEASURE") == "1":
                    svv[t + "fil_density"], svv[t + "fil_hc"] = 1.0, 2.1234
        elif cmd == "SET_VELOCITY_LIMIT":
            th.max_accel = float(params["ACCEL"])
        elif cmd == "SET_PRESSURE_ADVANCE":
            self.printer.applied.append(float(params["ADVANCE"]))


class FakePrinter:
    def __init__(self, config_dir, sim_kw, active_tool=0):
        self.reactor = FakeReactor()
        self.toolhead = FakeToolhead()
        self.gcode = FakeGcode(self)
        self.lc = FakeLoadCell(self.toolhead, sim_kw)
        self.fan = FakeStatusObj({"speed": 0.5})
        self.applied = []
        self.objects = {
            "toolhead": self.toolhead,
            "gcode": self.gcode,
            "load_cell_probe": FakeProbe(self.lc),
            "print_stats": FakeStatusObj({"state": "standby"}),
            "save_variables": FakeStatusObj({"variables": {"active_tool": active_tool}}),
            "gcode_macro TOOL_POSITIONS": object(),
            "fan": self.fan,
            "mcu": FakeMcu(self.toolhead),
        }
        self.config_dir = config_dir
        self.handlers = {}

    def get_reactor(self):
        return self.reactor

    def lookup_object(self, name, default=None):
        return self.objects.get(name, default)

    def lookup_objects(self, module=None):
        return []

    def register_event_handler(self, event, cb):
        self.handlers[event] = cb

    def get_start_args(self):
        return {"config_file": self.config_dir + "/printer.cfg"}


class FakeConfig:
    def __init__(self, printer, values=None):
        self.printer = printer
        self.values = values or {}

    def error(self, msg):
        return CmdError(msg)

    def get_printer(self):
        return self.printer

    def get_name(self):
        return "indx_auto_pa"

    def get(self, name, default=None):
        return str(self.values.get(name, default)) if self.values.get(name, default) is not None else None

    def getfloat(self, name, default=None, **kw):
        v = self.values.get(name, default)
        return None if v is None else float(v)

    def getint(self, name, default=None, **kw):
        return int(self.values.get(name, default))

    def getboolean(self, name, default=None):
        return bool(self.values.get(name, default))


class FakeGcmd:
    def __init__(self, printer, params):
        self.printer = printer
        self.params = {k.upper(): str(v) for k, v in params.items()}

    def get(self, name, default=None):
        return self.params.get(name, default)

    def get_float(self, name, default=None, **kw):
        v = self.params.get(name)
        return float(v) if v is not None else default

    def get_int(self, name, default=None, **kw):
        v = self.params.get(name)
        return int(v) if v is not None else default

    def respond_info(self, msg, log=True):
        self.printer.gcode.responses.append(msg)

    def error(self, msg):
        return CmdError(msg)
