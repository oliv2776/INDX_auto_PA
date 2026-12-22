# INDX auto PA - automatic pressure advance calibration with the INDX load cell
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# Measures pressure advance by extruding in the air: a slow / fast / slow
# square wave of extrusion speed, at a series of K values, read by the
# Smart Head's load cell. The idea and the analysis come from CNC Kitchen's
# PrusaPATuner (AGPL-3.0): https://github.com/CNCKitchen/PrusaPATuner
# The in-Klippy acquisition (load cell collector, exact transition times
# from toolhead lookahead callbacks, a small XY wobble so Klipper applies
# pressure advance to the moves) follows vzagranichnyy/KAPAT and
# G0BL1N/autopa (both AGPL-3.0).
#
# INDX / Kalico specifics handled here:
#   - the load cell is [load_cell_probe]'s (Kalico keeps it on that object);
#   - INDX Suite gates pressure advance (applied only while a print file
#     prints), so the sweep sets it on the extruder stepper directly and puts
#     back what was there, and the result is handed to SET_PRESSURE_ADVANCE
#     the normal way (INDX keeps it as the wanted value);
#   - K never goes through 0 during the sweep: a 0 -> on change right after
#     extruder motion can break Kalico's step generation (INDX EL-TC-130);
#   - a tool must be on the head; the part fan is stopped during the sweep;
#   - the XY wobble is sized from max_extrude_cross_section, so the INDX
#     Suite's value (50) can stay;
#   - the INDX load cell reads extrusion as a force drop: the analysis
#     orients the force itself.
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
import json
import logging
import math
import os
import re
import threading
import time

from . import flowtest as ft
from . import profiles as pf
from . import calib as cb
from . import slicer as sl


class _OnUse:
    """A sub-module imported the first time it is used. analysis, flow,
    report and retract need numpy: without it the module still loads, and
    profiles, the Orca export and check, the flow ratio test and the web
    page work; only the measurements say numpy is missing."""

    def __init__(self, name):
        self._name = name
        self._mod = None

    def __getattr__(self, attr):
        if self._mod is None:
            import importlib
            self._mod = importlib.import_module("." + self._name, __package__)
        return getattr(self._mod, attr)


an = _OnUse("analysis")
# = analysis.ESTIMATORS, here so that the config check needs no numpy
# (tests/test_i18n.py keeps them equal)
ESTIMATORS = ("bd", "fall", "segments", "integral", "phase", "exp")
fl = _OnUse("flow")
rp = _OnUse("report")
rt = _OnUse("retract")
from .i18n import I18N, T

_SLUG_RE = re.compile(r"[^A-Za-z0-9_+-]+")
_RESULT_ID_RE = re.compile(r"_\d{8}-\d{6}$")    # <filament>_<temp>C_<date>-<time>
# what _save adds to the meta of a measurement (left out when re-analysed)
_RESULT_KEYS = ("id", "kind", "curves", "k_opt", "k_opt_source", "k_spread", "estimates",
                "force_sign", "force_delta_g", "noise_g", "sample_rate_hz", "notes", "plans",
                "k_measured", "exp_ci", "exp_n")
# Kalico's INDX heater model: its temperature minus the reading. Past
# max_model_error (50 C) Kalico shuts down; the INDX heat watch sets the
# target to 0 at max_model_error - 10. The flow sweep stops before both:
# at max_model_error - MODEL_STOP, or when the next level would reach
# max_model_error - MODEL_AHEAD at the present rise per level.
MODEL_STOP = 15.0
MODEL_AHEAD = 12.0
# what INDX_AUTO_PA, INDX_MAX_FLOW, INDX_FLOW_TEMPS, INDX_RETRACT_TEST and
# INDX_PA_MODEL switch off when they end (cool_down, COOL=)
COOL_MODES = ("all", "nozzle", "none")


def _cools(cmd):
    """The measurement switches the heaters off when it ends, an error
    included (COOL= or cool_down: all, nozzle, none). Steps of a bigger
    command pass COOL=0: the outer command switches them off once."""
    def deco(fn):
        def wrapper(self, gcmd):
            mode = self._cool_mode(gcmd, cmd)
            if self._status("print_stats").get("state") in ("printing", "paused"):
                # the print's heaters: a measurement refused during a print
                # (or run in a pause) must never switch them off
                mode = "none"
            try:
                return fn(self, gcmd)
            finally:
                self._cool(gcmd, cmd, mode)
        wrapper.__name__ = fn.__name__
        wrapper.__doc__ = fn.__doc__
        return wrapper
    return deco


# distance kept from the axis limits when the park position is moved (mm)
PARK_MARGIN = 20.0
# heater PWM below this while the nozzle is CUT_DROP under target: the head
# stopped heating (not a lack of power), the flow sweep stops
POWER_CUT = 0.02
CUT_DROP = 3.0
# flow sweep: queued moves left when the next level is checked and queued,
# and the end of each level left out of its window (the flush stop)
FLOW_LEAD = 0.6
FLOW_END_TRIM = 0.1
# K search: slow legs before the cycles of each K measured on its own
SEARCH_LEAD = 2.0
# live force for the web page: samples kept (s) and their rate (Hz)
LIVE_WINDOW = 12.0
LIVE_RATE = 40.0
CALIB_FILE = "calibration.json"


def _slug(s):
    s = _SLUG_RE.sub("_", (s or "").strip()).strip("_")
    return s or "filament"


class IndxAutoPA:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object("gcode")
        self.name = config.get_name()

        self.vfr = config.getfloat("vfr", 19.24, above=0.0)
        self.vfr_low = config.getfloat("vfr_low", 1.92, above=0.0)
        self.tslow = config.getfloat("tslow", 1.0, above=0.1, maxval=10.0)
        self.tfast = config.getfloat("tfast", 0.25, above=0.05, maxval=10.0)
        self.cycles = config.getint("cycles", 8, minval=4, maxval=40)
        self.kstart = config.getfloat("kstart", 0.0, minval=0.0)
        self.kend = config.getfloat("kend", 0.08, minval=0.0)
        self.kstep = config.getfloat("kstep", 0.005, above=0.0)
        self.k_floor = config.getfloat("k_floor", 0.001, above=0.0)
        self.warmup = config.getfloat("warmup", 4.0, minval=1.0, maxval=30.0)
        self.maxfilament = config.getfloat("maxfilament", 600.0, above=0.0)
        self.wobble_axis = config.get("wobble_axis", "Y").strip().upper()
        if self.wobble_axis not in ("X", "Y"):
            raise config.error(T("indx_auto_pa: wobble_axis doit valoir X ou Y"))
        wob = config.get("wobble", "auto").strip().lower()
        if wob == "auto":
            self.wobble = None
        else:
            try:
                self.wobble = float(wob)
            except ValueError:
                raise config.error(T("indx_auto_pa: wobble doit valoir auto ou un nombre (mm)"))
            if self.wobble <= 0.0:
                raise config.error(T("indx_auto_pa: wobble doit être > 0 (sans "
                                   "mouvement XY Klipper n'applique pas le PA)"))
        self.accel = config.getfloat("accel", 1000.0, above=0.0)
        self.park_x = config.getfloat("park_x", None)
        self.park_y = config.getfloat("park_y", None)
        self.park_z = config.getfloat("park_z", 50.0, above=5.0)
        # heaters switched off at the end of each measurement (also on an
        # error): all (nozzle and bed), nozzle, none; COOL= on the command
        self.cool_down = str(config.get("cool_down", "all")).strip().lower()
        if self.cool_down not in COOL_MODES:
            raise config.error(T("[indx_auto_pa] cool_down : all, nozzle ou none"))
        # INDX_FLOW_TEMPS: each temperature this far from the others (and from
        # the park position), so its blob does not touch the next one; 0: off
        self.temps_spacing = config.getfloat("temps_spacing", 40.0, minval=0.0, maxval=150.0)
        self._park_offset = None
        self.apply_default = config.getboolean("apply", True)
        self.fan_off = config.getboolean("fan_off", True)
        self.sensor_delay = config.getfloat("sensor_delay", 0.003, minval=0.0, maxval=0.05)
        self.mode = config.get("mode", "secant").strip().lower()
        if self.mode not in ("secant", "grid"):
            raise config.error("indx_auto_pa: mode doit valoir secant ou grid")
        self.estimator = config.get("estimator", "median").strip().lower()
        if self.estimator not in ("median",) + ESTIMATORS:
            raise config.error("indx_auto_pa: estimator doit valoir median, "
                               + ", ".join(ESTIMATORS))
        self.keep_results = config.getint("keep_results", 10, minval=1, maxval=200)
        # INDX_MAX_FLOW
        self.flow_min = config.getfloat("flow_min", 5.0, above=0.0)
        self.flow_max = config.getfloat("flow_max", 35.0, above=0.0)
        self.flow_step = config.getfloat("flow_step", 1.5, above=0.0)
        self.flow_dwell = config.getfloat("flow_dwell", 2.0, minval=0.5, maxval=20.0)
        self.flow_settle = config.getfloat("flow_settle", 0.5, minval=0.1, maxval=0.9)
        self.flow_warmup = config.getfloat("flow_warmup", 3.0, minval=0.0, maxval=30.0)
        self.flow_derate = config.getfloat("flow_derate", 0.15, minval=0.0, maxval=0.5)
        # language of the console messages and reports (fr, en); the web
        # page's FR/EN button and INDX_AUTO_PA_LANGUAGE override it
        self.language = config.getchoice("language", {"fr": "fr", "en": "en"}, "fr") \
            if hasattr(config, "getchoice") else (config.get("language", "fr") or "fr")
        I18N.setup(self.printer, self.language)
        self.flow_temp_drop = config.getfloat("flow_temp_drop", 3.0, above=0.0)
        self.flow_abort_drop = config.getfloat("flow_abort_drop", 15.0, above=0.0)
        # INDX_FLOW_RATIO_TEST: start / end G-code (Orca's placeholders); empty:
        # those of the newest Orca G-code in the G-code folder
        self.flow_test_start = config.get("flow_test_start", "") or ""
        self.flow_test_end = config.get("flow_test_end", "") or ""

        config_file = self.printer.get_start_args().get("config_file", "")
        config_dir = os.path.dirname(config_file) or os.path.expanduser(
            "~/printer_data/config")
        self.results_dir = os.path.expanduser(
            config.get("results_dir", os.path.join(config_dir, "indx_auto_pa")))

        # results_dir under the config folder: what the web page lists
        # through Moonraker's "config" root (None when outside it)
        rel = os.path.relpath(os.path.realpath(self.results_dir),
                              os.path.realpath(config_dir))
        self._results_path = None if rel.startswith("..") else rel.replace(os.sep, "/")
        self.profiles = pf.ProfileStore(self.results_dir)
        self._load_cell = None
        self._last = {}
        self._activity = {"state": "idle"}

        self.printer.register_event_handler("klippy:ready", self._handle_ready)
        self.printer.register_event_handler("load_cell:tare", self._on_lc_event)
        self.printer.register_event_handler("load_cell:calibrate", self._on_lc_event)
        self.gcode.register_command("INDX_AUTO_PA", self.cmd_INDX_AUTO_PA,
                                    desc=T(self.cmd_INDX_AUTO_PA_help))
        self.gcode.register_command("INDX_AUTO_PA_APPLY", self.cmd_INDX_AUTO_PA_APPLY,
                                    desc=T(self.cmd_INDX_AUTO_PA_APPLY_help))
        self.gcode.register_command("INDX_AUTO_PA_RESULT", self.cmd_INDX_AUTO_PA_RESULT,
                                    desc=T(self.cmd_INDX_AUTO_PA_RESULT_help))
        self.gcode.register_command("INDX_MAX_FLOW", self.cmd_INDX_MAX_FLOW,
                                    desc=T(self.cmd_INDX_MAX_FLOW_help))
        self.gcode.register_command("INDX_AUTO_PA_PROFILE", self.cmd_INDX_AUTO_PA_PROFILE,
                                    desc=T(self.cmd_INDX_AUTO_PA_PROFILE_help))
        self.gcode.register_command("INDX_AUTO_PA_USE", self.cmd_INDX_AUTO_PA_USE,
                                    desc=T(self.cmd_INDX_AUTO_PA_USE_help))
        self.gcode.register_command("INDX_FILAMENT_HEAT", self.cmd_INDX_FILAMENT_HEAT,
                                    desc=T(self.cmd_INDX_FILAMENT_HEAT_help))
        self.gcode.register_command("INDX_FLOW_TEMPS", self.cmd_INDX_FLOW_TEMPS,
                                    desc=T(self.cmd_INDX_FLOW_TEMPS_help))
        self.gcode.register_command("INDX_FLOW_TEMPS_USE", self.cmd_INDX_FLOW_TEMPS_USE,
                                    desc=T(self.cmd_INDX_FLOW_TEMPS_USE_help))
        self.gcode.register_command("INDX_RETRACT_TEST", self.cmd_INDX_RETRACT_TEST,
                                    desc=T(self.cmd_INDX_RETRACT_TEST_help))
        self.gcode.register_command("INDX_AUTO_PA_LANGUAGE", self.cmd_INDX_AUTO_PA_LANGUAGE,
                                    desc="Language of the Auto PA messages and reports: "
                                         "LANG=fr|en (without LANG: the current one)")
        self.gcode.register_command("INDX_AUTO_PA_CHECK", self.cmd_INDX_AUTO_PA_CHECK,
                                    desc=T(self.cmd_INDX_AUTO_PA_CHECK_help))
        self.gcode.register_command("INDX_FLOW_RATIO_TEST", self.cmd_INDX_FLOW_RATIO_TEST,
                                    desc=T(self.cmd_INDX_FLOW_RATIO_TEST_help))
        self._last_flow = {}
        self._last_temps = {}
        self._last_retract = {}
        self._last_check = {}
        self._flow_info = {}
        self._live = {"on": False, "kind": None, "seq": 0, "t": [], "f": [], "t0": None}
        self._calib_on = None
        self._calib_cache = (None, None, None)
        self.gcode.register_command("INDX_AUTO_PA_CALIBRATE", self.cmd_INDX_AUTO_PA_CALIBRATE,
                                    desc=T(self.cmd_INDX_AUTO_PA_CALIBRATE_help))
        self.gcode.register_command("INDX_AUTO_PA_REANALYSE", self.cmd_INDX_AUTO_PA_REANALYSE,
                                    desc=T(self.cmd_INDX_AUTO_PA_REANALYSE_help))
        self.gcode.register_command("INDX_PA_MODEL", self.cmd_INDX_PA_MODEL,
                                    desc=T(self.cmd_INDX_PA_MODEL_help))

    # -- load cell -----------------------------------------------------------
    def _handle_ready(self):
        if self._load_cell is not None:
            return
        # Kalico: [load_cell_probe] keeps its LoadCell on the probe object.
        for name in ("load_cell_probe", "probe"):
            obj = self.printer.lookup_object(name, None)
            if obj is None:
                continue
            lc = getattr(obj, "_load_cell", None)
            if lc is None and hasattr(obj, "get_load_cell"):
                lc = obj.get_load_cell()
            if lc is not None and hasattr(lc, "get_collector"):
                self._load_cell = lc
                return
        for name, obj in self.printer.lookup_objects("load_cell"):
            if hasattr(obj, "get_collector"):
                self._load_cell = obj
                return

    def _on_lc_event(self, load_cell):
        if hasattr(load_cell, "get_collector"):
            self._load_cell = load_cell

    def _get_load_cell(self, gcmd):
        if self._load_cell is None:
            self._handle_ready()
        if self._load_cell is None:
            raise gcmd.error(T("INDX_AUTO_PA : aucune cellule de charge trouvée "
                             "([load_cell_probe] ou [load_cell])"))
        return self._load_cell

    # -- helpers -------------------------------------------------------------
    def _status(self, name):
        obj = self.printer.lookup_object(name, None)
        if obj is None:
            return {}
        try:
            return obj.get_status(self.reactor.monotonic())
        except Exception:
            return {}

    def _extruder_stepper(self):
        ext = self.printer.lookup_object("toolhead").get_extruder()
        return getattr(ext, "extruder_stepper", None)

    def _get_pa(self):
        es = self._extruder_stepper()
        if es is not None:
            return float(es.pressure_advance), float(es.pressure_advance_smooth_time)
        st = self.printer.lookup_object("toolhead").get_extruder().get_status(
            self.reactor.monotonic())
        return float(st.get("pressure_advance", 0.0)), float(st.get("smooth_time", 0.04))

    def _set_pa_direct(self, k, smooth):
        """On the extruder stepper itself: INDX Suite's SET_PRESSURE_ADVANCE
        wrapper would keep it as the wanted value and apply 0 outside a
        print (its pressure advance gate)."""
        es = self._extruder_stepper()
        if es is not None and hasattr(es, "_set_pressure_advance"):
            es._set_pressure_advance(k, smooth)
            return
        ext = self.printer.lookup_object("toolhead").get_extruder()
        self.gcode.run_script_from_command(
            "SET_PRESSURE_ADVANCE EXTRUDER=%s ADVANCE=%.6f SMOOTH_TIME=%.6f"
            % (ext.get_name(), k, smooth))

    def _indx_tool(self):
        """(indx_present, active_tool). INDX keeps the tool on the head in
        save_variables (active_tool, -1 = empty)."""
        indx = (self.printer.lookup_object("gcode_macro TOOL_POSITIONS", None) is not None
                or self.printer.lookup_object("indx", None) is not None)
        act = self._svv().get("active_tool", None)
        try:
            act = int(act) if act is not None else None
        except (TypeError, ValueError):
            act = None
        return indx, act

    def _svv(self):
        # INDX Suite reads indx_vars first when it exists, save_variables otherwise
        return (self._status("indx_vars").get("variables")
                or self._status("save_variables").get("variables") or {})

    def _indx_presets(self):
        """INDX's filament presets (variable_filament_presets of LOAD_FILAMENT):
        {"PLA": {"temp": 210, ...}, ...}, or {} without the INDX Suite."""
        pre = self._status("gcode_macro LOAD_FILAMENT").get("filament_presets")
        return pre if isinstance(pre, dict) else {}

    def _loaded(self):
        """What INDX records for the tool on the head: t<n>_material (empty =
        unloaded), t<n>_temp (its load temperature), t<n>_nozzle, t<n>_name."""
        _, act = self._indx_tool()
        if act is None or act < 0:
            return {}
        svv = self._svv()
        out = {"tool": act}
        mat = pf.clean_name(str(svv.get("t%d_material" % act) or ""))
        if mat:
            out["material"] = mat
        for key in ("temp", "nozzle"):
            try:
                v = float(svv.get("t%d_%s" % (act, key)) or 0.0)
            except (TypeError, ValueError):
                v = 0.0
            if v > 0.0:
                out[key] = v
        for key in ("name", "color"):
            v = svv.get("t%d_%s" % (act, key))
            if v:
                out[key] = str(v)
        heat = self._filament_heat(svv, act)
        if heat:
            out.update(heat)
        return out

    def _filament_heat(self, svv, tool):
        """The filament's heat capacity INDX keeps for the tool, for Kalico's
        heater model: {"heat": measured | preset | none, "dhc": density x heat
        capacity, the only thing the model uses}. As INDX's heat watch: a
        saved value equal to a LOAD_FILAMENT preset's was not measured. {}
        without the INDX Suite's presets."""
        presets = self._indx_presets()
        if not presets:
            return {}

        def num(v):
            try:
                return float(v or 0.0)
            except (TypeError, ValueError):
                return 0.0
        hc = num(svv.get("t%d_fil_hc" % tool))
        dens = num(svv.get("t%d_fil_density" % tool))
        if hc <= 0.0:
            return {"heat": "none"}
        same = any(isinstance(p, dict) and abs(num(p.get("hc")) - hc) < 1e-6 for p in presets.values())
        return {"heat": "preset" if same else "measured", "dhc": round(dens * hc, 4)}

    def _resolve_filament(self, gcmd, cmd):
        """The filament, profile and temperature of a measurement, completed
        with what INDX knows: the material loaded in the tool on the head,
        its load temperature, the profile's temperature, INDX's preset."""
        notes = []
        loaded = self._loaded()
        raw = gcmd.get("FILAMENT", "").strip()
        filament = pf.clean_name(raw) if raw else None
        if raw and not filament:
            raise gcmd.error(T("%s : FILAMENT=%s : un mot, lettres, chiffres, _ - + . "
                             "(40 au plus)") % (cmd, raw))
        if not filament and loaded.get("material"):
            filament = loaded["material"]
            notes.append(T("filament chargé dans T%d : %s") % (loaded["tool"], filament))
        raw_prof = gcmd.get("PROFILE", "").strip()
        profile = pf.clean_name(raw_prof) if raw_prof else filament
        if raw_prof and not profile:
            raise gcmd.error(T("%s : PROFILE=%s n'est pas un nom de profil") % (cmd, raw_prof))
        prof = self.profiles.get(profile) if profile else None
        material = (prof or {}).get("material") or filament
        target = gcmd.get_float("TEMP", None, minval=150.0, maxval=350.0)
        if target is None:
            ext = self.printer.lookup_object("toolhead").get_extruder()
            if not ext.get_status(self.reactor.monotonic()).get("target"):
                presets = self._indx_presets()
                pre = presets.get(material) if material else None
                if prof and prof.get("temp"):
                    target, why = float(prof["temp"]), T("profil %s") % profile
                elif loaded.get("temp") and loaded.get("material") == material:
                    target, why = loaded["temp"], T("température de chargement de T%d") % loaded["tool"]
                elif isinstance(pre, dict) and pre.get("temp"):
                    target, why = float(pre["temp"]), T("préréglage INDX %s") % material
                else:
                    why = None
                if why:
                    notes.append("TEMP=%.0f (%s)" % (target, why))
        warn = pf.range_warning(prof, target)
        if warn:
            notes.append("attention, %s" % warn)
        if notes:
            gcmd.respond_info(T("%s : %s") % (cmd, ", ".join(notes)))
        # the nozzle of the tool on the head: the one the measurement uses
        return {"filament": filament or "", "profile": profile, "material": material,
                "temp": target, "nozzle": loaded.get("nozzle")}

    def _preflight(self, gcmd, cmd):
        if self._status("print_stats").get("state") == "printing":
            raise gcmd.error(T("%s : impossible pendant une impression "
                             "(lance-le depuis la console)") % cmd)
        indx, active = self._indx_tool()
        if indx and (active is None or active < 0):
            raise gcmd.error(T("%s : aucun outil sur la tête. Prends un "
                             "outil (ou INDX_SEAT_TOOL_BY_HAND en mode un outil) "
                             "puis relance.") % cmd)
        return active

    def _cool_mode(self, gcmd, cmd):
        raw = gcmd.get("COOL", "").strip().lower()
        if not raw:
            return self.cool_down
        mode = {"0": "none", "1": "all"}.get(raw, raw)
        if mode not in COOL_MODES:
            raise gcmd.error(T("%s : COOL=all, nozzle ou none (1 ou 0)") % cmd)
        return mode

    def _cool(self, gcmd, cmd, mode):
        """Nozzle (the active extruder) and, with all, bed heaters to 0."""
        if mode == "none":
            return
        try:
            off = []
            self.gcode.run_script_from_command("M104 S0")
            off.append(T("buse"))
            if mode == "all" and self.printer.lookup_object("heater_bed", None) is not None:
                self.gcode.run_script_from_command("M140 S0")
                off.append(T("plateau"))
            gcmd.respond_info(T("%s : chauffe coupée (%s) ; COOL=0 pour la garder") % (cmd, ", ".join(off)))
        except Exception:
            logging.exception("indx_auto_pa: %s: failed to switch the heaters off", cmd)

    def _prepare(self, gcmd, target_temp, cmd):
        """Home if needed, park above the bed centre (Z first when going
        up), heat. Returns (nozzle temperature, axis_minimum, axis_maximum)."""
        toolhead = self.printer.lookup_object("toolhead")
        extruder = toolhead.get_extruder()
        homed = self._status("toolhead").get("homed_axes", "")
        if not all(a in homed for a in "xyz"):
            self._set_busy("homing")
            gcmd.respond_info(T("%s : prise d'origine (G28)") % cmd)
            self.gcode.run_script_from_command("G28")
        kin = self._status("toolhead")
        amin = kin.get("axis_minimum")
        amax = kin.get("axis_maximum")
        px = self.park_x if self.park_x is not None else 0.5 * (amin[0] + amax[0])
        py = self.park_y if self.park_y is not None else 0.5 * (amin[1] + amax[1])
        if self._park_offset:
            px = min(max(px + self._park_offset[0], amin[0] + PARK_MARGIN), amax[0] - PARK_MARGIN)
            py = min(max(py + self._park_offset[1], amin[1] + PARK_MARGIN), amax[1] - PARK_MARGIN)
        pz = min(self.park_z, amax[2] - 5.0)
        self._set_busy("moving")
        self.gcode.run_script_from_command("G90")
        cur = toolhead.get_position()
        if cur[2] < pz:
            self.gcode.run_script_from_command("G1 Z%.3f F600" % pz)
        self.gcode.run_script_from_command("G1 X%.3f Y%.3f F6000" % (px, py))
        self.gcode.run_script_from_command("G1 Z%.3f F600" % pz)
        if target_temp is not None:
            self._set_busy("heating")
            gcmd.respond_info(T("%s : chauffe à %.0f C") % (cmd, target_temp))
            self.gcode.run_script_from_command("M109 S%.1f" % target_temp)
        st = extruder.get_status(self.reactor.monotonic())
        if not st.get("can_extrude", False):
            self._activity = {"state": "idle"}
            raise gcmd.error(T("%s : buse trop froide (%.0f C) : passe "
                             "TEMP=<température du filament>") % (cmd, st.get("temperature", 0.0)))
        temp = float(st.get("target", 0.0)) or float(st.get("temperature", 0.0))
        return temp, amin, amax

    def _setting(self, var, default):
        """A value set in the INDX Suite settings card (variable_<var> of
        [gcode_macro _INDX_AUTO_PA], see indx_auto_pa_suite.cfg), else the
        [indx_auto_pa] value."""
        v = self._status("gcode_macro _INDX_AUTO_PA").get(var)
        if v is None or isinstance(v, bool):
            return default
        try:
            return type(default)(v) if default is not None else float(v)
        except (TypeError, ValueError):
            return default

    def _sensor_delay(self):
        ms = self._setting("sensor_delay_ms", None)
        return self.sensor_delay if ms is None else max(0.0, min(0.05, ms / 1000.0))

    def _set_busy(self, state, eta_s=0.0):
        self._activity = {"state": state, "eta_s": float(eta_s),
                          "started": self.reactor.monotonic()}

    # -- INDX_AUTO_PA ------------------------------------------------------
    cmd_INDX_AUTO_PA_help = (
        T("Calibre le pressure advance avec la cellule de charge (extrusion dans "
        "l'air). TEMP= FILAMENT= KSTART= KEND= KSTEP= VFR= VFR_LOW= CYCLES= "
        "MODE=SECANT|GRID APPLY=0|1 ESTIMATOR=median|bd|fall|segments|integral|phase|exp"))

    @_cools("INDX_AUTO_PA")
    def cmd_INDX_AUTO_PA(self, gcmd):
        import numpy as np  # noqa: F401  (fail early if missing)

        active = self._preflight(gcmd, "INDX_AUTO_PA")
        fil = self._resolve_filament(gcmd, "INDX_AUTO_PA")
        P = self._pa_params(gcmd, "INDX_AUTO_PA")
        out = self._pa_run(gcmd, "INDX_AUTO_PA", fil, P, active)
        self._report(gcmd, out["res"], out["meta"], P["apply"], out["orig_pa"], out["id"])

    def _pa_params(self, gcmd, cmd, **over):
        """The settings of one sweep, from the command (over: forced values)."""
        P = {
            "vfr": gcmd.get_float("VFR", self.vfr, above=0.0),
            "vfr_low": gcmd.get_float("VFR_LOW", self.vfr_low, above=0.0),
            "tslow": gcmd.get_float("TSLOW", self.tslow, above=0.1, maxval=10.0),
            "tfast": gcmd.get_float("TFAST", self.tfast, above=0.05, maxval=10.0),
            "cycles": gcmd.get_int("CYCLES", self._setting("cycles", self.cycles), minval=4, maxval=40),
            "kstart": gcmd.get_float("KSTART", self.kstart, minval=0.0),
            "kend": gcmd.get_float("KEND", self._setting("kend", self.kend), minval=0.0),
            "kstep": gcmd.get_float("KSTEP", self._setting("kstep", self.kstep), above=0.0),
            "warmup": gcmd.get_float("WARMUP", self.warmup, minval=1.0, maxval=30.0),
            "maxmm": gcmd.get_float("MAXFILAMENT", self.maxfilament, above=0.0),
            "apply": bool(gcmd.get_int("APPLY", int(self.apply_default), minval=0, maxval=1)),
            "save_profile": bool(gcmd.get_int("SAVE_PROFILE", 1, minval=0, maxval=1)),
            "estimator": gcmd.get("ESTIMATOR", self.estimator).strip().lower(),
            "mode": gcmd.get("MODE", self.mode).strip().lower(),
        }
        P.update(over)
        if P["estimator"] not in ("median",) + ESTIMATORS:
            raise gcmd.error(T("%s : ESTIMATOR inconnu") % cmd)
        if P["mode"] not in ("grid", "secant"):
            raise gcmd.error(T("%s : MODE doit valoir SECANT ou GRID") % cmd)
        if P["kend"] <= P["kstart"]:
            raise gcmd.error(T("%s : KEND doit être > KSTART") % cmd)
        ks = []
        k = P["kstart"]
        while k <= P["kend"] + 1e-9:
            kv = round(max(k, self.k_floor), 6)
            if not ks or kv > ks[-1] + 1e-9:
                ks.append(kv)
            k += P["kstep"]
        if len(ks) < 4:
            raise gcmd.error(T("%s : il faut au moins 4 valeurs de K "
                             "(élargis KSTART/KEND ou réduis KSTEP)") % cmd)
        P["ks"] = ks
        return P

    def _pa_run(self, gcmd, cmd, fil, P, active):
        """One pressure advance sweep: prepare, measure (every K of the grid,
        or a search of the zero crossing), analyse, save. Returns {res, meta,
        id, orig_pa}."""
        lc = self._get_load_cell(gcmd)
        sensor_delay = self._sensor_delay()
        toolhead = self.printer.lookup_object("toolhead")
        filament, target_temp = fil["filament"], fil["temp"]
        ks = P["ks"]
        tslow, tfast, cycles, warmup = P["tslow"], P["tfast"], P["cycles"], P["warmup"]

        extruder = toolhead.get_extruder()
        area = getattr(extruder, "filament_area", math.pi * 0.875 ** 2)
        fast = P["vfr"] / area
        slow = P["vfr_low"] / area
        if fast <= slow:
            raise gcmd.error(T("%s : VFR doit être > VFR_LOW") % cmd)
        slow_mm = slow * tslow
        fast_mm = fast * tfast
        search = P["mode"] == "secant"
        # a search measures each K on its own, after a lead of SEARCH_LEAD slow legs
        lead_n = SEARCH_LEAD if search else 1.0
        per_k_mm = lead_n * slow_mm + cycles * (fast_mm + slow_mm)
        per_k_s = lead_n * tslow + cycles * (tfast + tslow)
        total_mm = len(ks) * per_k_mm + (warmup - lead_n) * slow_mm
        if total_mm > P["maxmm"]:
            raise gcmd.error(
                T("%s : le balayage extruderait %.0f mm de filament "
                "(> MAXFILAMENT %.0f). Réduis CYCLES, la plage de K ou VFR.")
                % (cmd, total_mm, P["maxmm"]))
        expect = min(len(ks), 3 + int(math.ceil(math.log(max(2, len(ks)), 2)))) if search else len(ks)
        duration = expect * per_k_s + (warmup - lead_n) * tslow
        expect_mm = expect * per_k_mm + (warmup - lead_n) * slow_mm

        # Wobble: the smallest XY move per leg that max_extrude_cross_section
        # allows (Klipper applies pressure advance only to moves with XY).
        max_leg_e = max(slow * tslow * warmup, fast * tfast)
        max_ratio = getattr(extruder, "max_extrude_ratio", None)
        wobble = self.wobble
        if wobble is None:
            wobble = 0.05
            if max_ratio:
                wobble = max(wobble, max_leg_e / (0.9 * max_ratio))
            wobble = math.ceil(wobble * 100.0) / 100.0
            if wobble > 3.0:
                raise gcmd.error(
                    T("%s : max_extrude_cross_section trop bas pour ce "
                    "débit (il faudrait %.1f mm de déplacement XY par segment). "
                    "Baisse VFR ou WARMUP.") % (cmd, wobble))
        elif max_ratio and max_leg_e / wobble > max_ratio:
            raise gcmd.error(
                T("%s : wobble %.3f mm trop petit pour "
                "max_extrude_cross_section (il faut au moins %.3f mm), mets "
                "wobble: auto") % (cmd, wobble, max_leg_e / max_ratio))

        temp, amin, amax = self._prepare(gcmd, target_temp, cmd)

        axis_idx = {"X": 0, "Y": 1}[self.wobble_axis]
        base = toolhead.get_position()[axis_idx]
        lo_pos = base
        hi_pos = base + wobble
        if hi_pos > amax[axis_idx] - 1.0:
            hi_pos = base - wobble

        if search:
            gcmd.respond_info(
                T("%s : recherche du K entre %.4f et %.4f (pas %.4f), environ %d "
                "valeurs sur %d, %d cycles, %.1f / %.1f mm3/s, environ %.0f s et "
                "%.0f mm de filament.\nLe filament sort dans l'air au-dessus du "
                "plateau : ne touche pas la tête pendant la mesure.")
                % (cmd, ks[0], ks[-1], P["kstep"], expect, len(ks), cycles,
                   P["vfr_low"], P["vfr"], duration, expect_mm))
        else:
            gcmd.respond_info(
                T("%s : %d valeurs de K de %.4f à %.4f, %d cycles, "
                "%.1f / %.1f mm3/s, environ %.0f s et %.0f mm de filament.\n"
                "Le filament sort dans l'air au-dessus du plateau : ne touche pas "
                "la tête pendant la mesure.") % (cmd, len(ks), ks[0], ks[-1], cycles,
                                                P["vfr_low"], P["vfr"], duration, total_mm))

        orig_pa, smooth = self._get_pa()
        fan_speed = None
        if self.fan_off and self.printer.lookup_object("fan", None) is not None:
            fan_speed = float(self._status("fan").get("speed", 0.0))
            self.gcode.run_script_from_command("M106 S0")
        old_accel = self._status("toolhead").get("max_accel")
        wob = [False]

        def _leg(e_amt, dur):
            wob[0] = not wob[0]
            f = (wobble / dur) * 60.0
            self.gcode.run_script_from_command(
                "G1 %s%.4f E%.5f F%.3f" % (self.wobble_axis, hi_pos if wob[0] else lo_pos,
                                           e_amt, f))

        def _run(kvals, first_lead, t_origin):
            """Measure kvals in one go (one collector). Returns (plans with
            times relative to t_origin or to their own start, samples, errs,
            t_start)."""
            toolhead.wait_moves()
            # a K set with the queue empty and the extruder still: a 0 -> on
            # change must never happen right after extruder motion
            self._set_pa_direct(kvals[0], smooth)
            toolhead.dwell(0.3)
            t_start = toolhead.get_last_move_time()
            collector = lc.get_collector()
            collector.start_collecting(min_time=t_start)
            plans = []
            try:
                for i, kv in enumerate(kvals):
                    if i:
                        self._set_pa_direct(kv, smooth)
                    t_k0 = toolhead.get_last_move_time()
                    rising, falling = [], []
                    lead = tslow * (first_lead if i == 0 else 1.0)
                    _leg(slow * lead, lead)
                    for _ in range(cycles):
                        toolhead.register_lookahead_callback(lambda pt, a=rising: a.append(pt))
                        _leg(fast * tfast, tfast)
                        toolhead.register_lookahead_callback(lambda pt, a=falling: a.append(pt))
                        _leg(slow * tslow, tslow)
                    t_k1 = toolhead.get_last_move_time()
                    plans.append(an.KPlan(k=kv, t_start=t_k0, t_end=t_k1,
                                          rising=rising, falling=falling))
                samples, errs = collector.collect_until(toolhead.get_last_move_time())
            finally:
                try:
                    if hasattr(collector, "stop_collecting") and collector.is_started:
                        collector.stop_collecting()
                    else:
                        collector.is_started = False
                except Exception:
                    logging.exception("indx_auto_pa: collector release failed")
            return plans, samples, errs

        self._set_busy("sweep", duration)
        self._live_start(lc, "pa")
        plans, samples, errs = [], [], 0
        search_info = None
        t0 = None
        try:
            self.gcode.run_script_from_command("M83")
            self.gcode.run_script_from_command("SET_VELOCITY_LIMIT ACCEL=%.0f" % self.accel)
            if not search:
                plans, samples, errs = _run(ks, warmup, None)
                t0 = plans[0].t_start if plans else toolhead.get_last_move_time()
            else:
                done = {}
                why = "ends"
                fallback = False
                while True:
                    kv, why = an.secant_next(ks, done)
                    if kv is None:
                        break
                    if why == "grid":
                        fallback = True
                    pl, smp, e = _run([kv], warmup if not plans else SEARCH_LEAD, None)
                    if t0 is None:
                        t0 = pl[0].t_start
                    plans.extend(pl)
                    samples.extend(smp)
                    errs = e
                    p = pl[0]
                    one = an.KPlan(k=p.k, t_start=p.t_start - t0, t_end=p.t_end - t0,
                                   rising=[r - t0 for r in p.rising],
                                   falling=[f - t0 for f in p.falling])
                    tt, ff = self._samples_to_arrays(smp, t0)
                    try:
                        done[kv] = an.single_k_area(tt, ff, one, slow, fast, tslow, tfast,
                                                    smooth_time=smooth, sensor_delay=sensor_delay)
                    except Exception:
                        logging.exception("indx_auto_pa: search step failed")
                        done[kv] = float("nan")
                    if len(done) > len(ks):
                        break
                search_info = {"measured": len(done), "grid": len(ks), "fallback": fallback}
                if fallback:
                    gcmd.respond_info(T("%s : pas de changement de signe entre les deux "
                                        "bouts de la plage, toute la grille est mesurée")
                                      % cmd)
        finally:
            self._live_stop()
            try:
                toolhead.wait_moves()
                self._set_pa_direct(orig_pa, smooth)
            except Exception:
                logging.exception("indx_auto_pa: failed to restore pressure advance")
            try:
                if old_accel:
                    self.gcode.run_script_from_command(
                        "SET_VELOCITY_LIMIT ACCEL=%.0f" % old_accel)
                if fan_speed is not None:
                    self.gcode.run_script_from_command("M106 S%.0f" % (fan_speed * 255.0))
            except Exception:
                logging.exception("indx_auto_pa: failed to restore accel / fan")
            self._activity = {"state": "idle"}

        # print times -> sweep relative; the K in increasing order
        for p in plans:
            p.t_start -= t0
            p.t_end -= t0
            p.rising = [r - t0 for r in p.rising]
            p.falling = [f - t0 for f in p.falling]
        plans.sort(key=lambda p: p.k)
        t_rel, force = self._samples_to_arrays(samples, t0)
        if len(t_rel) < 100:
            raise gcmd.error(T("%s : presque aucun échantillon de la "
                             "cellule de charge (%d, erreurs=%s)") % (cmd, len(t_rel), errs))

        gcmd.respond_info(T("%s : mesure terminée, analyse en cours...") % cmd)
        self._set_busy("analysis")
        used_mm = sum((SEARCH_LEAD if search else 1.0) * slow_mm + cycles * (fast_mm + slow_mm)
                      for _ in plans) + (warmup - lead_n) * slow_mm
        meta = {
            "filament": filament, "temp": temp, "tool": active,
            "profile": fil["profile"], "material": fil["material"], "nozzle": fil["nozzle"],
            "save_profile": P["save_profile"],
            "vfr": P["vfr"], "vfr_low": P["vfr_low"], "tslow": tslow, "tfast": tfast,
            "cycles": cycles, "ks": [p.k for p in plans], "kstep": P["kstep"],
            "k_range": [ks[0], ks[-1]], "mode": P["mode"], "search": search_info,
            "wobble": wobble, "accel": self.accel,
            "wobble_axis": self.wobble_axis, "smooth_time": smooth,
            "sensor_delay": sensor_delay, "estimator": P["estimator"],
            "filament_mm": used_mm, "filament_area": area, "errors": str(errs),
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        res, html, curves = self._analyse_pa(gcmd, cmd, t_rel, force, plans, meta)
        result_id = None
        try:
            result_id = self._save(res, meta, t_rel, force, plans, html, curves)
        except Exception:
            logging.exception("indx_auto_pa: failed to save the results")
        return {"res": res, "meta": meta, "id": result_id, "orig_pa": orig_pa}

    def _analyse_pa(self, gcmd, cmd, t_rel, force, plans, meta):
        """analysis.analyse_sweep in a thread (the reactor keeps running),
        the estimator, the calibration on known K, the report. Returns (res,
        html, curves)."""
        out = {}
        area = meta.get("filament_area") or math.pi * 0.875 ** 2
        slow, fast = meta["vfr_low"] / area, meta["vfr"] / area
        model = self._calib_model()

        def _work():
            try:
                res = an.analyse_sweep(t_rel, force, plans, slow_v=slow, fast_v=fast,
                                       slow_half_s=meta["tslow"], fast_half_s=meta["tfast"],
                                       smooth_time=meta["smooth_time"],
                                       sensor_delay=meta["sensor_delay"])
                an.recommend(res, [p.k for p in plans], method=meta["estimator"])
                if meta["estimator"] == "median":
                    cb.apply(res, model)
                out["res"] = res
                out["html"] = rp.build_html(res, meta, t_rel, force, plans)
                out["curves"] = rp.pa_curves(res, meta, t_rel, force, plans)
            except Exception as e:
                logging.exception("indx_auto_pa: analysis failed")
                out["err"] = e

        th = threading.Thread(target=_work, name="indx_auto_pa")
        th.daemon = True
        th.start()
        while th.is_alive():
            self.reactor.pause(self.reactor.monotonic() + 0.2)
        self._activity = {"state": "idle"}
        if "err" in out:
            raise gcmd.error(T("%s : l'analyse a échoué (%s)") % (cmd, out["err"]))
        return out["res"], out["html"], out.get("curves")

    def _samples_to_arrays(self, samples, t0):
        import numpy as np

        t, f = [], []
        use_counts = any(len(s) < 2 or s[1] is None for s in samples)
        for s in samples:
            if use_counts:
                tare = s[3]
                if isinstance(tare, (list, tuple)):
                    tare = sum(tare)
                f.append(float(s[2]) - float(tare or 0))
            else:
                f.append(float(s[1]))
            t.append(float(s[0]) - t0)
        return np.asarray(t, dtype=float), np.asarray(f, dtype=float)

    # -- report / apply -------------------------------------------------------
    def _report(self, gcmd, res, meta, apply_, orig_pa, result_id):
        ks = meta["ks"]
        lines = ["INDX_AUTO_PA %s%s, %.0f C" % (
            ("T%d " % meta["tool"]) if meta.get("tool") is not None and meta["tool"] >= 0 else "",
            meta["filament"] or T("(filament sans nom)"), meta["temp"])]
        if res.force_delta == res.force_delta:
            lines.append(T("  signal : %.0f g entre lent et rapide, bruit %.1f g, %.0f Hz")
                         % (res.force_delta, res.noise_std, res.sample_rate_hz))
        for name in an.ESTIMATORS:
            v = res.estimates.get(name)
            lines.append("  %-44s %s" % (T(an.ESTIMATOR_LABELS[name]) + T(" :"),
                                          ("%.4f" % v) if v is not None else "-"))
        if res.exp_ci:
            lines.append(T("  intervalle à 90 %% de la réponse exponentielle : %.4f - %.4f "
                           "(%d fronts)") % (res.exp_ci[0], res.exp_ci[1], res.exp_n))
        if meta.get("search"):
            si = meta["search"]
            lines.append(T("  recherche : %d valeurs de K mesurées sur %d") % (si["measured"], si["grid"]))
        k = res.k_opt
        if k is not None:
            spread = (T(" (écart entre estimateurs %.4f)") % res.k_spread
                      if res.k_spread is not None else "")
            lines.append(T("  => K recommandé : %.4f%s") % (k, spread))
            lines.append("     (%s)" % res.k_opt_source)
            edge = 0.5 * meta["kstep"]
            if k <= ks[0] + edge:
                lines.append(T("  ATTENTION : K au bord bas de la plage, relance avec "
                             "un KSTART plus petit"))
            elif k >= ks[-1] - edge:
                lines.append(T("  ATTENTION : K au bord haut de la plage, relance avec "
                             "KEND=%.3f") % (ks[-1] * 1.5))
            if res.k_spread is not None and res.k_spread > 3 * meta["kstep"]:
                lines.append(T("  ATTENTION : les estimateurs ne sont pas d'accord, "
                             "regarde le rapport avant de faire confiance au résultat"))
        else:
            lines.append(T("  => pas de K fiable (voir les notes)"))
        for n in res.notes:
            lines.append(T("  note : %s") % n)

        applied = False
        if k is not None and apply_:
            self.gcode.run_script_from_command("SET_PRESSURE_ADVANCE ADVANCE=%.4f" % k)
            applied = True
            lines.append(T("  Appliqué : SET_PRESSURE_ADVANCE ADVANCE=%.4f") % k)
            indx, _ = self._indx_tool()
            if indx:
                lines.append(T("  (INDX Suite l'applique pendant les impressions ; le "
                             "slicer le remplace par celui du profil filament)"))
        lines.append(T("  Mets %.4f dans le profil filament de ton slicer.") % k
                     if k is not None else "")
        lines.append(self._save_pa_profile(res, meta, result_id))
        if result_id:
            lines.append(T("  Rapport : %s/%s.html") % (
                os.path.basename(self.results_dir.rstrip("/")), result_id))
        gcmd.respond_info("\n".join(l for l in lines if l))

        self._last = {
            "id": result_id, "k_opt": k, "k_opt_source": res.k_opt_source,
            "k_spread": res.k_spread, "estimates": res.estimates,
            "k_measured": res.k_measured, "exp_ci": res.exp_ci,
            "filament": meta["filament"], "temp": meta["temp"], "tool": meta["tool"],
            "applied": applied, "orig_pa": orig_pa, "notes": list(res.notes),
            "created": meta["created"],
        }

    def _save_pa_profile(self, res, meta, result_id):
        """Keep the K in the filament's profile; the line to print."""
        name = meta.get("profile")
        k = res.k_opt
        if not meta.get("save_profile") or not name or k is None:
            return ""
        ks, edge = meta["ks"], 0.5 * meta["kstep"]
        if k <= ks[0] + edge or k >= ks[-1] - edge:
            return (T("  Profil %s non mis à jour : K au bord de la plage (relance avec "
                    "une plage plus large)") % name)
        try:
            self.profiles.record_pa(name, k, temp=meta.get("temp"), material=meta.get("material"),
                                    nozzle=meta.get("nozzle"), vfr=meta.get("vfr"),
                                    result=result_id, spread=res.k_spread)
        except (ValueError, OSError) as e:
            return T("  Profil %s non enregistré : %s") % (name, e)
        return T("  Profil %s : K %.4f enregistré (INDX_AUTO_PA_USE NAME=%s l'applique)") % (
            name, k, name) + self._nozzle_line(name, meta.get("nozzle"))

    # -- calibration on known K, re-analysis, adaptive PA ----------------------
    cmd_INDX_AUTO_PA_CALIBRATE_help = (
        T("Recalage du K mesuré sur les K validés à l'impression (KNOWN_K= des "
        "profils). ENABLE=1 l'applique aux prochaines mesures, ENABLE=0 l'arrête ; "
        "sans paramètre : l'état"))

    def cmd_INDX_AUTO_PA_CALIBRATE(self, gcmd):
        en = gcmd.get_int("ENABLE", None, minval=0, maxval=1)
        if en is not None:
            self._calib_set(bool(en))
        m = self._calib_model()
        on = self._calib_enabled()
        lines = [T("INDX_AUTO_PA : recalage %s") % (T("activé") if on else T("désactivé"))]
        if not m:
            lines.append(T("  Aucun K validé à l'impression : donne-le avec "
                           "INDX_AUTO_PA_PROFILE NAME=<profil> KNOWN_K=<K>, après une mesure."))
        else:
            lines.append(T("  %d K validé(s) ; écart médian avec la mesure %.0f %%, "
                           "après recalage %.0f %%") % (m["n"], 100 * m["err_before"],
                                                         100 * (m["err_after"] or 0.0)))
            if m["mode"] == "weighted":
                lines.append(T("  par estimateur (facteur, erreur) : ") + ", ".join(
                    "%s ×%.2f %.0f %%" % (e, m["scales"][e], 100 * m["errors"][e])
                    for e in sorted(m["weights"], key=lambda e: -m["weights"][e])))
            else:
                lines.append(T("  facteur appliqué au K mesuré : ×%.2f") % m["scale"])
            for r in m["pairs"]:
                lines.append(T("  %s : validé %.4f, mesuré %.4f, recalé %.4f") % (
                    r["name"], r["known"], r["measured"], r["calibrated"] or 0.0))
        gcmd.respond_info("\n".join(lines))

    cmd_INDX_AUTO_PA_REANALYSE_help = (
        T("Refait l'analyse de mesures de pressure advance enregistrées, sans rien "
        "extruder (estimateurs, recalage). ID=<mesure> ou ALL=1 ; PROFILES=1 met "
        "aussi à jour le K des profils qui viennent de ces mesures"))

    def cmd_INDX_AUTO_PA_REANALYSE(self, gcmd):
        import numpy as np

        cmd = "INDX_AUTO_PA_REANALYSE"
        rid = gcmd.get("ID", "").strip()
        all_ = gcmd.get_int("ALL", 0, minval=0, maxval=1)
        upd = gcmd.get_int("PROFILES", 0, minval=0, maxval=1)
        if rid and not _RESULT_ID_RE.search(rid):
            raise gcmd.error(T("%s : ID=%s n'est pas une mesure") % (cmd, rid))
        if rid:
            ids = [rid]
        elif all_:
            try:
                names = sorted(os.listdir(self.results_dir))
            except OSError:
                names = []
            ids = [n[:-4] for n in names if n.endswith(".npz") and _RESULT_ID_RE.search(n[:-4])]
        else:
            raise gcmd.error(T("%s : donne ID=<mesure> ou ALL=1") % cmd)
        lines = []
        n = 0
        for r in ids:
            base = os.path.join(self.results_dir, r)
            try:
                with open(base + ".json", encoding="utf-8") as f:
                    data = json.load(f)
                if data.get("kind") != "pressure_advance":
                    continue
                cap = np.load(base + ".npz")
                t_rel, force = cap["t"].astype(float), cap["force"].astype(float)
            except (OSError, ValueError, KeyError) as e:
                lines.append(T("  %s : illisible (%s)") % (r, e))
                continue
            plans = sorted((an.KPlan(k=p["k"], t_start=p["t_start"], t_end=p["t_end"],
                                     rising=list(p["rising"]), falling=list(p["falling"]))
                            for p in data.get("plans") or []), key=lambda p: p.k)
            if not plans:
                continue
            meta = {k: v for k, v in data.items() if k not in _RESULT_KEYS}
            meta.setdefault("filament_area", math.pi * 0.875 ** 2)
            meta.setdefault("estimator", "median")
            meta["ks"] = [p.k for p in plans]
            meta["reanalysed"] = time.strftime("%Y-%m-%d %H:%M:%S")
            self._set_busy("analysis")
            res, html, curves = self._analyse_pa(gcmd, cmd, t_rel, force, plans, meta)
            self._save(res, meta, t_rel, force, plans, html, curves, rid=r)
            n += 1
            old = data.get("k_opt")
            lines.append(T("  %s : K %s -> %s") % (
                r, "%.4f" % old if old is not None else "-",
                "%.4f" % res.k_opt if res.k_opt is not None else "-"))
            name = meta.get("profile")
            p = self.profiles.get(name) if name else None
            pa = (p or {}).get("pa") or {}
            if (upd and p and res.k_opt is not None and pa.get("result") == r
                    and pa.get("source", "mesure") == "mesure"):
                self.profiles.record_pa(name, res.k_opt, temp=pa.get("temp"),
                                        nozzle=pa.get("nozzle"), vfr=pa.get("vfr"),
                                        result=r, spread=res.k_spread)
                lines.append(T("    profil %s : K %.4f") % (name, res.k_opt))
        self._activity = {"state": "idle"}
        gcmd.respond_info(T("%s : %d mesure(s)\n") % (cmd, n) + "\n".join(lines))

    cmd_INDX_PA_MODEL_help = (
        T("Mesure le K à plusieurs débits rapides, pour le pressure advance adaptatif "
        "d'Orca. FILAMENT= TEMP= FLOWS=5,10,15,20 (mm3/s) et les réglages "
        "d'INDX_AUTO_PA (MODE= KSTART= KEND= KSTEP= CYCLES=)"))

    @_cools("INDX_PA_MODEL")
    def cmd_INDX_PA_MODEL(self, gcmd):
        import numpy as np  # noqa: F401

        cmd = "INDX_PA_MODEL"
        active = self._preflight(gcmd, cmd)
        fil = self._resolve_filament(gcmd, cmd)
        prof = self.profiles.get(fil["profile"]) if fil["profile"] else None
        maxf = ((prof or {}).get("flow") or {}).get("max_flow")
        raw = gcmd.get("FLOWS", "").strip()
        try:
            flows = [float(x) for x in raw.replace(";", ",").split(",") if x.strip()] if raw else None
        except ValueError:
            raise gcmd.error(T("%s : FLOWS=%s : des débits en mm3/s séparés par des virgules")
                             % (cmd, raw))
        if flows is None:
            top = maxf if maxf else 20.0
            flows = [round(top * x, 1) for x in (0.25, 0.5, 0.75, 1.0)]
        flows = sorted(set(flows))
        if not 2 <= len(flows) <= 6 or flows[0] < 1.0 or flows[-1] > 60.0:
            raise gcmd.error(T("%s : de 2 à 6 débits entre 1 et 60 mm3/s") % cmd)
        if maxf and flows[-1] > maxf * 1.05:
            gcmd.respond_info(T("%s : attention, %.1f mm3/s dépasse le débit max du profil "
                                "(%.1f)") % (cmd, flows[-1], maxf))
        save = bool(gcmd.get_int("SAVE_PROFILE", 1, minval=0, maxval=1))
        points = []
        for i, q in enumerate(flows):
            gcmd.respond_info(T("%s : débit %d sur %d, %.1f mm3/s") % (cmd, i + 1, len(flows), q))
            P = self._pa_params(gcmd, cmd, vfr=q, vfr_low=min(self.vfr_low, 0.25 * q),
                                apply=False, save_profile=False)
            out = self._pa_run(gcmd, cmd, fil, P, active)
            res = out["res"]
            points.append({"flow": q, "k": res.k_opt, "result": out["id"],
                           "spread": res.k_spread})
            gcmd.respond_info(T("%s : %.1f mm3/s : K %s") % (
                cmd, q, "%.4f" % res.k_opt if res.k_opt is not None else "-"))
        good = [p for p in points if p["k"] is not None]
        lines = [T("%s %s : K selon le débit") % (cmd, fil["filament"] or "")]
        for p in points:
            lines.append("  %5.1f mm3/s : %s" % (p["flow"], "%.4f" % p["k"] if p["k"] is not None else "-"))
        if len(good) >= 2 and good[-1]["k"] > good[0]["k"] * 1.1:
            lines.append(T("  Attention : le K monte avec le débit, l'inverse de ce qu'Orca "
                           "attend. Vérifie l'extrudeur et relance."))
        if save and fil["profile"] and len(good) >= 2:
            self.profiles.record_pa_model(fil["profile"], good, self.accel,
                                          temp=out["meta"]["temp"], nozzle=fil["nozzle"])
            lines.append(T("  Profil %s : %d points, exportés dans le profil Orca "
                           "(pressure advance adaptatif)") % (fil["profile"], len(good)))
        elif len(good) < 2:
            lines.append(T("  Moins de deux K fiables : rien d'enregistré."))
        gcmd.respond_info("\n".join(lines))

    cmd_INDX_AUTO_PA_APPLY_help = (T("Applique le K du dernier INDX_AUTO_PA (ou K=) "
                                   "avec SET_PRESSURE_ADVANCE"))

    def cmd_INDX_AUTO_PA_APPLY(self, gcmd):
        k = gcmd.get_float("K", None, minval=0.0, maxval=2.0)
        if k is None:
            k = self._last.get("k_opt")
        if k is None:
            raise gcmd.error(T("INDX_AUTO_PA_APPLY : pas de K (donne K=, ou lance "
                             "INDX_AUTO_PA d'abord)"))
        self.gcode.run_script_from_command("SET_PRESSURE_ADVANCE ADVANCE=%.4f" % k)
        gcmd.respond_info(T("INDX_AUTO_PA : SET_PRESSURE_ADVANCE ADVANCE=%.4f") % k)

    cmd_INDX_AUTO_PA_RESULT_help = T("Affiche le résultat du dernier INDX_AUTO_PA")

    def cmd_INDX_AUTO_PA_RESULT(self, gcmd):
        if not self._last and not self._last_flow:
            gcmd.respond_info(T("INDX_AUTO_PA : pas encore de mesure depuis le démarrage"))
            return
        gcmd.respond_info(json.dumps({"pressure_advance": self._last,
                                      "max_flow": self._last_flow},
                                     indent=1, ensure_ascii=False, default=_json_default))

    def _activity_status(self, eventtime):
        a = dict(self._activity)
        if "started" in a:
            a["elapsed_s"] = round(max(0.0, eventtime - a.pop("started")), 1)
        return a

    def _defaults(self):
        """The values a command uses when a parameter is left out (config,
        overridden by the INDX Suite settings card): shown by the web page."""
        return {
            "kstart": self.kstart, "kend": self._setting("kend", self.kend),
            "kstep": self._setting("kstep", self.kstep),
            "cycles": self._setting("cycles", self.cycles),
            "vfr": self.vfr, "vfr_low": self.vfr_low, "tslow": self.tslow,
            "tfast": self.tfast, "warmup": self.warmup, "estimator": self.estimator,
            "mode": self.mode,
            "apply": self.apply_default, "maxfilament": self.maxfilament,
            "flow_min": self.flow_min, "flow_max": self._setting("flow_max", self.flow_max),
            "flow_step": self._setting("flow_step", self.flow_step),
            "flow_dwell": self.flow_dwell, "flow_warmup": self.flow_warmup,
            "flow_derate": self._setting("flow_derate", self.flow_derate),
            "flow_fan": 100.0 * self._setting("flow_fan", 0.0),
        }

    def get_status(self, eventtime):
        sensor = getattr(self._load_cell, "sensor", None)
        return {
            "has_load_cell": self._load_cell is not None,
            "sensor": getattr(sensor, "sensor_type", None),
            "activity": self._activity_status(eventtime),
            "last": self._last,
            "last_flow": self._last_flow,
            "last_temps": self._last_temps,
            "last_retract": self._last_retract,
            "last_check": self._last_check,
            "flow_info": self._flow_info,
            "defaults": self._defaults(),
            "profiles": self.profiles.status(),
            "loaded": self._loaded(),
            "presets": {k: v.get("temp") for k, v in self._indx_presets().items()
                        if isinstance(v, dict)},
            "results_path": self._results_path,
            "language": I18N.language(),
            "live": self._live_status(),
            "calibration": self._calib_status(),
        }

    # -- live force ----------------------------------------------------------
    def _live_start(self, lc, kind):
        """Keep the last LIVE_WINDOW seconds of the load cell, at LIVE_RATE,
        for the web page's live chart."""
        live = {"on": True, "kind": kind, "seq": self._live.get("seq", 0) + 1,
                "t": [], "f": [], "t0": None, "next": 0.0}
        self._live = live
        if not hasattr(lc, "add_client"):
            return

        def _client(msg, live=live):
            if not live["on"]:
                return False
            for s in msg.get("data") or []:
                try:
                    t = float(s[0])
                    f = s[1] if len(s) > 1 and s[1] is not None else (
                        float(s[2]) - float(sum(s[3]) if isinstance(s[3], (list, tuple)) else s[3] or 0))
                    f = float(f)
                except (TypeError, ValueError, IndexError):
                    continue
                if live["t0"] is None:
                    live["t0"] = t
                if t < live["next"]:
                    continue
                live["next"] = t + 1.0 / LIVE_RATE
                live["t"].append(round(t - live["t0"], 3))
                live["f"].append(round(f, 1))
            n = int(LIVE_WINDOW * LIVE_RATE)
            if len(live["t"]) > n:
                del live["t"][:-n]
                del live["f"][:-n]
            live["seq"] += 1
            return True

        try:
            lc.add_client(_client)
        except Exception:
            logging.exception("indx_auto_pa: live force not available")

    def _live_stop(self):
        self._live["on"] = False

    def _live_status(self):
        lv = self._live
        return {"on": lv["on"], "kind": lv["kind"], "seq": lv["seq"],
                "t": list(lv["t"]), "f": list(lv["f"])}

    # -- calibration on known K ------------------------------------------------
    def _calib_enabled(self):
        if self._calib_on is None:
            try:
                with open(os.path.join(self.results_dir, CALIB_FILE), encoding="utf-8") as f:
                    self._calib_on = bool(json.load(f).get("enabled", False))
            except (OSError, ValueError):
                self._calib_on = False
        return self._calib_on

    def _calib_set(self, on):
        os.makedirs(self.results_dir, exist_ok=True)
        _atomic_write(os.path.join(self.results_dir, CALIB_FILE),
                      json.dumps({"enabled": bool(on)}))
        self._calib_on = bool(on)
        self._calib_cache = (None, None, None)

    def _calib_model(self):
        model = cb.fit(cb.pairs(self.profiles.profiles))
        if model is not None:
            model["enabled"] = self._calib_enabled()
        return model

    def _calib_status(self):
        snap = self.profiles.status()
        key = (id(snap), self._calib_enabled())
        if self._calib_cache[0] != key:
            try:
                m = self._calib_model()
            except Exception:
                logging.exception("indx_auto_pa: calibration model")
                m = None
            # snap kept in the cache: its id cannot be reused while cached
            self._calib_cache = (key, m or {"n": 0, "enabled": self._calib_enabled()}, snap)
        return self._calib_cache[1]

    # -- INDX_MAX_FLOW -------------------------------------------------------
    cmd_INDX_MAX_FLOW_help = (
        T("Mesure le débit volumique max de la hotend avec la cellule de charge "
        "(paliers de débit dans l'air). TEMP= FILAMENT= MIN= MAX= STEP= DWELL= FAN="))

    def _watch_overvoltage(self, heater):
        """Kalico's INDX heater receives an overvoltage flag from the head's coil
        driver with every nozzle report and drops it. Keep its changes: they say
        whether the head cut the coil itself. Returns the event list, or None
        when this is not an INDX heater."""
        ih = getattr(getattr(heater, "control", None), "indx_heater", None)
        if ih is None or not hasattr(ih, "_process_report_nozzle_temp"):
            return None
        st = getattr(ih, "_indx_auto_pa_ov", None)
        if st is None:
            st = {"value": None, "events": []}
            orig = ih._process_report_nozzle_temp
            reactor = self.reactor

            def wrapped(params, _orig=orig, _st=st):
                try:
                    v = int(params["overvoltage"])
                    if _st["value"] is not None and v != _st["value"]:
                        _st["events"].append((reactor.monotonic(), _st["value"], v,
                                              params["power"] / 1e6,
                                              params["nozzle"] / 100.0 - 273.15))
                        logging.info("indx_auto_pa: INDX coil overvoltage flag %s -> %s "
                                     "(power %.2f, nozzle %.1f C)", _st["value"], v,
                                     params["power"] / 1e6,
                                     params["nozzle"] / 100.0 - 273.15)
                    _st["value"] = v
                except Exception:
                    pass
                return _orig(params)
            ih._process_report_nozzle_temp = wrapped
            ih._indx_auto_pa_ov = st
        del st["events"][:]
        return st

    def _flow_wait_lead(self, toolhead, mcu):
        """Wait until the queued moves end within FLOW_LEAD s. Flushes the
        lookahead: the extruder stops for a few ms at the end of the level."""
        end = toolhead.get_last_move_time()
        if mcu is None:
            return
        while True:
            now = self.reactor.monotonic()
            left = end - mcu.estimated_print_time(now)
            if left <= FLOW_LEAD:
                return
            self.reactor.pause(now + min(0.05, left - FLOW_LEAD))

    def _model_gap(self, heater, eventtime=None):
        """(gap, max_model_error): Kalico's INDX heater model temperature minus
        the reading, and the gap at which Kalico shuts down; (None, None)
        without that model (another heater, model not valid, calibration)."""
        ih = getattr(getattr(heater, "control", None), "indx_heater", None)
        if ih is None:
            return None, None
        try:
            tm = getattr(ih, "thermal_model", None)
            if tm is None or not tm.is_valid():
                return None, None
            lim = float(getattr(ih, "max_model_error", 0.0) or 0.0)
            if not 0.0 < lim < 1e6:
                return None, None
            now = eventtime if eventtime is not None else self.reactor.monotonic()
            if hasattr(heater, "get_temp"):
                cur = float(heater.get_temp(now)[0])
            else:
                cur = float(heater.get_status(now)["temperature"])
            return float(tm.temperature) - cur, lim
        except Exception:
            return None, None

    def _flow_heat_check(self, extruder, heater, temp, q, mstate=None):
        """Reason to stop the sweep before level q, or None. Compared with the
        sweep's own temperature: a target dropped to 0 must stop it too.
        mstate: {"prev": gap at the last check, "stopped", "lim"} for the
        heater model's gap."""
        now = self.reactor.monotonic()
        st = dict(extruder.get_status(now))
        if heater is not None:
            try:
                st.update(heater.get_status(now))
            except Exception:
                logging.exception("indx_auto_pa: heater status")
        cur, tgt = st.get("temperature"), st.get("target") or 0.0
        if cur is None:
            return None
        if not tgt and temp:
            return (T("la consigne de la buse est passée à 0 (%.0f °C) : arrêt avant "
                    "%.1f mm³/s") % (cur, q))
        ref = tgt or temp
        if not ref:
            return None
        power = st.get("power")
        if (power is not None and math.isfinite(power) and power < POWER_CUT
                and cur < ref - CUT_DROP):
            return (T("chauffe coupée : puissance %.0f %% avec la buse à %.0f °C pour "
                    "%.0f °C demandés (la chauffe ne manquait pas de puissance, elle "
                    "s'est arrêtée) : arrêt avant %.1f mm³/s") % (100 * power, cur, ref, q))
        if cur < ref - self.flow_abort_drop:
            return (T("buse à %.0f °C pour %.0f °C demandés : arrêt avant "
                    "%.1f mm³/s") % (cur, ref, q))
        if mstate is not None and heater is not None:
            gap, lim = self._model_gap(heater, now)
            if gap is not None:
                mstate["lim"] = lim
                prev = mstate.get("prev")
                rise = max(0.0, gap - prev) if prev is not None else 0.0
                mstate["prev"] = gap
                if gap >= lim - MODEL_STOP or gap + rise >= lim - MODEL_AHEAD:
                    mstate["stopped"] = True
                    return (T("le modèle de chauffe de Kalico attend la buse %.0f °C plus chaude "
                            "qu'elle n'est (+%.0f °C au dernier palier ; la surveillance de "
                            "chauffe de l'INDX coupe à %.0f °C, Kalico s'arrête à %.0f °C) : "
                            "arrêt avant %.1f mm³/s") % (gap, rise, lim - 10.0, lim, q))
        return None

    @_cools("INDX_MAX_FLOW")
    def cmd_INDX_MAX_FLOW(self, gcmd):
        import numpy as np

        lc = self._get_load_cell(gcmd)
        sensor_delay = self._sensor_delay()
        toolhead = self.printer.lookup_object("toolhead")
        active = self._preflight(gcmd, "INDX_MAX_FLOW")

        fil = self._resolve_filament(gcmd, "INDX_MAX_FLOW")
        filament, target_temp = fil["filament"], fil["temp"]
        save_profile = bool(gcmd.get_int("SAVE_PROFILE", 1, minval=0, maxval=1))
        qmin = gcmd.get_float("MIN", self.flow_min, above=0.0)
        qmax = gcmd.get_float("MAX", self._setting("flow_max", self.flow_max), above=0.0)
        qstep = gcmd.get_float("STEP", self._setting("flow_step", self.flow_step), above=0.0)
        dwell = gcmd.get_float("DWELL", self.flow_dwell, minval=0.5, maxval=20.0)
        settle = gcmd.get_float("SETTLE", self.flow_settle, minval=0.1, maxval=0.9)
        warmup = gcmd.get_float("WARMUP", self.flow_warmup, minval=0.0, maxval=30.0)
        derate = gcmd.get_float("DERATE", self._setting("flow_derate", self.flow_derate),
                                minval=0.0, maxval=0.5)
        maxmm = gcmd.get_float("MAXFILAMENT", self.maxfilament, above=0.0)
        fan_pct = gcmd.get_float("FAN", 100.0 * self._setting("flow_fan", 0.0),
                                 minval=0.0, maxval=100.0)
        if qmax <= qmin:
            raise gcmd.error(T("INDX_MAX_FLOW : MAX doit être > MIN"))
        n = int(round((qmax - qmin) / qstep)) + 1
        flows = [round(qmin + i * qstep, 3) for i in range(n)]
        flows = [q for q in flows if q <= qmax + 1e-9]
        if len(flows) < 6:
            raise gcmd.error(T("INDX_MAX_FLOW : il faut au moins 6 paliers "
                             "(réduis STEP ou élargis MIN/MAX)"))

        extruder = toolhead.get_extruder()
        area = getattr(extruder, "filament_area", math.pi * 0.875 ** 2)
        feeds = [q / area for q in flows]
        max_e_v = getattr(extruder, "max_e_velocity", None)
        if max_e_v is not None and feeds[-1] > max_e_v:
            raise gcmd.error(
                T("INDX_MAX_FLOW : %.1f mm³/s demande %.1f mm/s de filament, plus que "
                "max_extrude_only_velocity (%.1f) : monte-le dans [extruder] ou "
                "baisse MAX (au plus %.1f)") % (flows[-1], feeds[-1], max_e_v,
                                               max_e_v * area))
        total_mm = sum(f * dwell for f in feeds) + feeds[0] * warmup
        if total_mm > maxmm:
            raise gcmd.error(
                T("INDX_MAX_FLOW : le test extruderait %.0f mm de filament "
                "(> MAXFILAMENT %.0f). Réduis MAX, DWELL ou augmente STEP.")
                % (total_mm, maxmm))
        duration = len(flows) * dwell + warmup

        temp, _amin, _amax = self._prepare(gcmd, target_temp, "INDX_MAX_FLOW")
        gcmd.respond_info(
            T("INDX_MAX_FLOW : %d paliers de %.1f à %.1f mm³/s, %.1f s chacun, "
            "environ %.0f s et %.0f mm de filament.\n"
            "Le filament sort dans l'air : les derniers paliers peuvent faire "
            "sauter l'extrudeur : c'est voulu, la mesure va jusqu'au dernier palier.")
            % (len(flows), flows[0], flows[-1], dwell, duration, total_mm))

        fan_speed = None
        if self.printer.lookup_object("fan", None) is not None:
            fan_speed = float(self._status("fan").get("speed", 0.0))
            self.gcode.run_script_from_command("M106 S%.0f" % (fan_pct * 2.55))

        heater = extruder.get_heater() if hasattr(extruder, "get_heater") else None
        mcu = self.printer.lookup_object("mcu", None)
        ov = self._watch_overvoltage(heater)
        sweep_start = self.reactor.monotonic()
        hist = []
        mhist = []
        mstate = {"prev": None, "stopped": False, "lim": None}

        def _heater_cb(eventtime):
            try:
                st = heater.get_status(eventtime)
                pt = mcu.estimated_print_time(eventtime)
                hist.append((pt, st["temperature"], st["target"], st.get("power", float("nan"))))
                g, _lim = self._model_gap(heater, eventtime)
                if g is not None:
                    mhist.append((pt, g))
            except Exception:
                logging.exception("indx_auto_pa: heater sample")
                return self.reactor.NEVER
            return eventtime + 0.1

        max_chunk = max(1.0, 0.95 * getattr(extruder, "max_e_dist", 50.0))

        def _extrude(feed, dur):
            mm = feed * dur
            parts = max(1, int(math.ceil(mm / max_chunk)))
            for _ in range(parts):
                self.gcode.run_script_from_command(
                    "G1 E%.5f F%.3f" % (mm / parts, feed * 60.0))

        levels = []
        aborted = None
        timer = None
        self._set_busy("flow", duration)
        self._live_start(lc, "flow")
        collector = lc.get_collector()
        samples = []
        errs = 0
        try:
            self.gcode.run_script_from_command("M83")
            toolhead.wait_moves()
            if heater is not None and mcu is not None:
                timer = self.reactor.register_timer(_heater_cb, self.reactor.NOW)
            t0 = toolhead.get_last_move_time()
            collector.start_collecting(min_time=t0)
            if warmup > 0:
                _extrude(feeds[0], warmup)
            # no-flow hold: the tare window
            toolhead.dwell(1.5)
            tare_end = toolhead.get_last_move_time()
            for i, (q, feed) in enumerate(zip(flows, feeds)):
                if i > 0:
                    # Kalico queues up to ~4 s ahead (2 s of lookahead, 2 s of
                    # buffer): two levels. Let the queue run down to FLOW_LEAD
                    # first, so the check below is about the level running now.
                    self._flow_wait_lead(toolhead, mcu)
                aborted = self._flow_heat_check(extruder, heater, temp, q, mstate)
                if aborted:
                    break
                lv = fl.FlowLevel(flow=q, feed=feed, t_start=0.0, t_end=0.0)
                toolhead.register_lookahead_callback(
                    lambda pt, lv=lv: setattr(lv, "t_start", pt - t0))
                _extrude(feed, dwell)
                levels.append(lv)
            t_end = toolhead.get_last_move_time()
            for i, lv in enumerate(levels):
                # each level ends with the short stop of the lookahead flush
                lv.t_end = (levels[i + 1].t_start - FLOW_END_TRIM if i + 1 < len(levels)
                            else t_end - t0)
            samples, errs = collector.collect_until(t_end)
        finally:
            self._live_stop()
            try:
                if collector.is_started:
                    collector.stop_collecting()
            except Exception:
                logging.exception("indx_auto_pa: collector release failed")
            if timer is not None:
                self.reactor.unregister_timer(timer)
            try:
                if fan_speed is not None:
                    self.gcode.run_script_from_command("M106 S%.0f" % (fan_speed * 255.0))
            except Exception:
                logging.exception("indx_auto_pa: failed to restore the fan")
            self._activity = {"state": "idle"}

        t_rel, force = self._samples_to_arrays(samples, t0)
        if len(t_rel) < 100:
            raise gcmd.error(T("INDX_MAX_FLOW : presque aucun échantillon de la "
                             "cellule de charge (%d, erreurs=%s)") % (len(t_rel), errs))
        h = np.asarray(hist, dtype=float).reshape(-1, 4)
        if len(h):
            h[:, 0] -= t0       # heater times relative to the sweep origin
        mg = np.asarray(mhist, dtype=float).reshape(-1, 2)
        if len(mg):
            mg[:, 0] -= t0
        if mstate["lim"] is None:
            mstate["lim"] = self._model_gap(heater)[1] if heater is not None else None
        gap_limit = (mstate["lim"] - MODEL_STOP) if mstate["lim"] else None
        meta = {
            "kind": "max_flow", "filament": filament, "temp": temp, "tool": active,
            "profile": fil["profile"], "material": fil["material"], "nozzle": fil["nozzle"],
            "save_profile": save_profile,
            "flows": [lv.flow for lv in levels], "step": qstep, "dwell": dwell,
            "settle": settle, "warmup": warmup, "derate": derate, "fan_pct": fan_pct,
            "sensor_delay": sensor_delay, "filament_mm": total_mm,
            "filament_area": area, "aborted": aborted, "errors": str(errs),
            "model_limit": mstate["lim"], "model_stop": bool(mstate["stopped"]),
            "tare_window": [tare_end - t0 - 1.2, tare_end - t0 - 0.2],
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        ov_note = None
        if ov is not None:
            evs = [e for e in ov["events"] if e[0] >= sweep_start]
            if evs:
                e = evs[0]
                ov_note = (T("la tête a signalé une surtension de sa bobine de chauffe "
                           "%.1f s après le début (indicateur %s -> %s, puissance %.0f %%, "
                           "buse %.0f °C), %d changement(s) en tout")
                           % (e[0] - sweep_start, e[1], e[2], 100 * e[3], e[4], len(evs)))
            meta["overvoltage_events"] = [[round(e[0] - sweep_start, 2), e[1], e[2],
                                           round(e[3], 3), round(e[4], 1)] for e in evs]
            meta["overvoltage_flag"] = ov["value"]
        gcmd.respond_info(T("INDX_MAX_FLOW : mesure terminée, analyse en cours..."))
        self._set_busy("analysis")
        out = {}

        heat_state = self._loaded().get("heat")

        def _work():
            try:
                res = fl.analyse_flow(
                    t_rel, force, levels, tuple(meta["tare_window"]), settle_frac=settle,
                    heater_t=h[:, 0] if len(h) else None,
                    heater_temp=h[:, 1] if len(h) else None,
                    heater_target=h[:, 2] if len(h) else None,
                    heater_power=h[:, 3] if len(h) else None,
                    sensor_delay=sensor_delay, derate=derate,
                    temp_drop=self.flow_temp_drop,
                    heater_gap_t=mg[:, 0] if len(mg) else None,
                    heater_gap=mg[:, 1] if len(mg) else None,
                    gap_limit=gap_limit, model_stop=bool(mstate["stopped"]))
                if res.model_flow is not None:
                    if heat_state == "measured":
                        res.notes.append(
                            T("ce filament est déjà mesuré (INDX_FILAMENT_HEAT) : la limite vaut aussi "
                              "à l'impression, la surveillance de chauffe y mettrait l'impression en "
                              "pause. Si elle te paraît basse, refais la mesure, ou celle du "
                              "ventilateur de pièce (INDX_CAL_FAN)"))
                    else:
                        res.notes.append(
                            T("pour aller plus loin, mesure ce filament : INDX_FILAMENT_HEAT (sa "
                              "capacité thermique, pour le modèle de chauffe), puis refais la mesure. "
                              "Sinon cette limite vaut aussi à l'impression : la surveillance de "
                              "chauffe y mettrait l'impression en pause"))
                if aborted:
                    res.notes.insert(0, aborted)
                if ov_note:
                    res.notes.insert(0, ov_note)
                out["res"] = res
                out["html"] = rp.build_flow_html(res, meta, t_rel, force)
                out["curves"] = rp.flow_curves(res, meta, t_rel, force, h)
            except Exception as e:
                logging.exception("indx_auto_pa: flow analysis failed")
                out["err"] = e

        th = threading.Thread(target=_work, name="indx_max_flow")
        th.daemon = True
        th.start()
        while th.is_alive():
            self.reactor.pause(self.reactor.monotonic() + 0.2)
        self._activity = {"state": "idle"}
        if "err" in out:
            raise gcmd.error(T("INDX_MAX_FLOW : l'analyse a échoué (%s)") % (out["err"],))
        res = out["res"]
        rid = None
        try:
            rid = self._save_flow(res, meta, t_rel, force, h, out["html"], out.get("curves"), mg)
        except Exception:
            logging.exception("indx_auto_pa: failed to save the flow results")
        self._report_flow(gcmd, res, meta, rid)
        return res, meta, rid

    def _report_flow(self, gcmd, res, meta, rid):
        lines = ["INDX_MAX_FLOW %s%s, %.0f C%s" % (
            ("T%d " % meta["tool"]) if meta.get("tool") is not None and meta["tool"] >= 0 else "",
            meta["filament"] or T("(filament sans nom)"), meta["temp"],
            T(", ventilateur %.0f %%") % meta["fan_pct"] if meta["fan_pct"] else "")]
        for key, val in res.markers().items():
            lines.append("  %-40s %s" % (T(fl.MARKER_LABELS[key]) + T(" :"),
                                          ("%.1f mm³/s" % val) if val is not None else "-"))
        if res.above_range:
            lines.append(T("  => pas de limite jusqu'à %.1f mm³/s : relance avec "
                         "MAX=%.0f") % (res.recommended_max_flow, res.recommended_max_flow * 1.5))
        elif res.recommended_max_flow is not None:
            lines.append(T("  => limite %.1f mm³/s (%s), débit max conseillé %.1f mm³/s "
                         "(-%.0f %%)") % (res.limit_flow, res.limit_source,
                                         res.recommended_max_flow, 100 * res.derate))
            lines.append(T("  Mets %.1f mm³/s en débit volumique max dans le profil "
                         "filament du slicer.") % res.recommended_max_flow)
            if res.recommended_external is not None and res.recommended_external < res.recommended_max_flow:
                lines.append(T("  Parois extérieures : premiers signes à %.1f mm³/s, %.1f mm³/s "
                               "conseillés (Max external volumetric speed d'Orca)")
                             % (res.early_flow, res.recommended_external))
        for note in res.notes:
            lines.append(T("  note : %s") % note)
        name = meta.get("profile")
        if meta.get("save_profile") and name and res.recommended_max_flow is not None:
            if res.above_range:
                lines.append(T("  Profil %s non mis à jour : aucune limite atteinte") % name)
            else:
                try:
                    self.profiles.record_flow(
                        name, res.recommended_max_flow, temp=meta.get("temp"),
                        material=meta.get("material"), nozzle=meta.get("nozzle"),
                        limit=res.limit_flow, fan=meta.get("fan_pct"), result=rid,
                        external=res.recommended_external)
                    lines.append(T("  Profil %s : débit max %.1f mm³/s enregistré")
                                 % (name, res.recommended_max_flow) + self._nozzle_line(name, meta.get("nozzle")))
                except (ValueError, OSError) as e:
                    lines.append(T("  Profil %s non enregistré : %s") % (name, e))
        if rid:
            lines.append(T("  Rapport : %s/%s.html") % (
                os.path.basename(self.results_dir.rstrip("/")), rid))
        gcmd.respond_info("\n".join(lines))
        self._last_flow = {
            "id": rid, "max_flow": res.recommended_max_flow, "limit_flow": res.limit_flow,
            "limit_source": res.limit_source, "above_range": res.above_range,
            "external": res.recommended_external, "early_flow": res.early_flow,
            "markers": res.markers(), "filament": meta["filament"], "temp": meta["temp"],
            "tool": meta["tool"], "notes": list(res.notes), "created": meta["created"],
        }

    def _save_flow(self, res, meta, t_rel, force, hist, html, curves=None, model_gap=None):
        import numpy as np

        os.makedirs(self.results_dir, exist_ok=True)
        rid = "flow_%s_%dC_%s" % (_slug(meta["filament"]), round(meta["temp"] or 0),
                                  time.strftime("%Y%m%d-%H%M%S"))
        base = os.path.join(self.results_dir, rid)
        summary = dict(meta)
        summary.update({
            "id": rid, "curves": curves, "max_flow": res.recommended_max_flow, "limit_flow": res.limit_flow,
            "external": res.recommended_external, "early_flow": res.early_flow,
            "limit_source": res.limit_source, "above_range": res.above_range,
            "markers": res.markers(), "force_sign": res.force_sign, "tare": res.tare,
            "sample_rate_hz": res.sample_rate_hz, "notes": res.notes,
            "fit": None if res.fit is None else {
                "a": res.fit.a, "b": res.fit.b, "c": res.fit.c,
                "n_points": res.fit.n_points, "r_squared": res.fit.r_squared},
            "levels": [{"flow": lv.flow, "feed": lv.feed, "t_start": lv.t_start,
                        "t_end": lv.t_end} for lv in res.levels],
        })
        _atomic_write(base + ".json", json.dumps(_nonan(summary), indent=1, default=_json_default,
                                                 ensure_ascii=False))
        rows = [T("flow_mm3s;feed_mms;n_samples;force_mean_g;force_std_g;force_median_g;"
                "fit_g;temp_mean;temp_min;power_mean;model_gap_c")]
        for lv in res.levels:
            fit_v = float(res.fit.eval(lv.flow)) if res.fit is not None else None
            rows.append(";".join(_fmt(v) for v in (
                lv.flow, lv.feed, lv.n_samples, lv.force_mean, lv.force_std,
                lv.force_median, fit_v, lv.temp_mean, lv.temp_min, lv.power_mean,
                lv.gap_max)))
        _atomic_write(base + ".csv", "\n".join(rows) + "\n")
        _atomic_write(base + ".html", html)
        tmp = base + ".tmp.npz"
        np.savez_compressed(tmp, t=np.asarray(t_rel, dtype=np.float32),
                            force=np.asarray(force, dtype=np.float32),
                            heater=np.asarray(hist, dtype=np.float64),
                            model_gap=np.asarray(model_gap if model_gap is not None else [],
                                                 dtype=np.float64).reshape(-1, 2))
        os.replace(tmp, base + ".npz")
        self._prune()
        return rid


    # -- INDX_FLOW_TEMPS -----------------------------------------------------
    cmd_INDX_FLOW_TEMPS_help = (
        T("Mesure le débit max à plusieurs températures et propose la plus basse qui "
        "donne le débit voulu. TEMPS=240,245,250 FILAMENT= TARGET=<mm³/s> APPLY=0|1 "
        "PA=0|1 CHOICE=flow|balance|quality, plus les paramètres d'INDX_MAX_FLOW "
        "(MIN= MAX= STEP= ...)"))

    @_cools("INDX_FLOW_TEMPS")
    def cmd_INDX_FLOW_TEMPS(self, gcmd):
        self._preflight(gcmd, "INDX_FLOW_TEMPS")
        fil = self._resolve_filament(gcmd, "INDX_FLOW_TEMPS")
        raw = gcmd.get("TEMPS", "").strip()
        if raw:
            try:
                temps = sorted({float(x) for x in raw.replace(";", ",").split(",") if x.strip()})
            except ValueError:
                raise gcmd.error(T("INDX_FLOW_TEMPS : TEMPS=240,245,250 (des nombres séparés "
                                 "par des virgules)"))
        else:
            br = ((self.profiles.get(fil["profile"]) if fil["profile"] else None) or {}).get("brand") or {}
            temps = pf.range_temps(fil["temp"] or None, br.get("temp_min"), br.get("temp_max"))
            if not temps:
                raise gcmd.error(T("INDX_FLOW_TEMPS : donne TEMPS=240,245,250 (ou TEMP= pour "
                                 "tester de TEMP-10 à TEMP+10)"))
            if br.get("temp_min") is not None or br.get("temp_max") is not None:
                gcmd.respond_info(T("INDX_FLOW_TEMPS : températures gardées dans la plage du "
                                  "fabricant (%s-%s °C)") % (
                                      "%.0f" % br["temp_min"] if br.get("temp_min") is not None else "?",
                                      "%.0f" % br["temp_max"] if br.get("temp_max") is not None else "?"))
        if len(temps) < 2 or len(temps) > 8:
            raise gcmd.error(T("INDX_FLOW_TEMPS : de 2 à 8 températures"))
        if temps[0] < 150.0 or temps[-1] > 350.0:
            raise gcmd.error(T("INDX_FLOW_TEMPS : températures entre 150 et 350 °C"))
        target = gcmd.get_float("TARGET", None, above=0.0)
        apply_ = bool(gcmd.get_int("APPLY", 1, minval=0, maxval=1))
        run_pa = bool(gcmd.get_int("PA", 0, minval=0, maxval=1))
        spacing = gcmd.get_float("SPACING", self.temps_spacing, minval=0.0, maxval=150.0)
        choice = gcmd.get("CHOICE", "").strip().lower() or None
        if choice is not None and choice not in PROPOSAL_LABELS:
            raise gcmd.error(T("INDX_FLOW_TEMPS : CHOICE=flow, balance ou quality"))
        save_profile = bool(gcmd.get_int("SAVE_PROFILE", 1, minval=0, maxval=1))
        gcmd.respond_info(
            T("INDX_FLOW_TEMPS : débit max à %s °C, %d mesures d'environ 1 min (plus la "
            "chauffe), autant de fois le filament d'INDX_MAX_FLOW.")
            % (", ".join("%.0f" % t for t in temps), len(temps)))
        over = {"SAVE_PROFILE": 0, "COOL": "0"}
        if fil["filament"]:
            over["FILAMENT"] = fil["filament"]
        if fil["profile"]:
            over["PROFILE"] = fil["profile"]
        rows = []
        spots = [None] * len(temps)
        if spacing > 0:
            kin = self._status("toolhead")
            amin, amax = kin.get("axis_minimum"), kin.get("axis_maximum")
            if amin and amax:
                cx = self.park_x if self.park_x is not None else 0.5 * (amin[0] + amax[0])
                cy = self.park_y if self.park_y is not None else 0.5 * (amin[1] + amax[1])
                spots = spread_spots(len(temps), spacing, (cx, cy),
                                     (amin[0] + PARK_MARGIN, amax[0] - PARK_MARGIN),
                                     (amin[1] + PARK_MARGIN, amax[1] - PARK_MARGIN))
        for temp, spot in zip(temps, spots):
            over["TEMP"] = temp
            row = {"temp": temp, "tool": None}
            if spot is not None:
                row["park_offset"] = [round(spot[0], 1), round(spot[1], 1)]
                gcmd.respond_info(T("INDX_FLOW_TEMPS : %.0f °C à %+.0f, %+.0f mm du point de mesure")
                                  % (temp, spot[0], spot[1]))
            self._park_offset = spot
            try:
                res, meta, rid = self.cmd_INDX_MAX_FLOW(_Params(gcmd, over))
                row.update({"max_flow": res.recommended_max_flow, "limit": res.limit_flow,
                            "external": res.recommended_external, "early_flow": res.early_flow,
                            "source": res.limit_source, "above_range": bool(res.above_range),
                            "result": rid, "notes": list(res.notes),
                            "stopped": meta.get("aborted"),
                            "cut_flow": res.heater_flow if res.heater_cut else None,
                            "fit": None if res.fit is None else {
                                "a": res.fit.a, "b": res.fit.b, "c": res.fit.c,
                                "r_squared": res.fit.r_squared},
                            "levels": _series_levels(res)})
                _mark_stop(row)
                if row["tool"] is None:
                    row["tool"] = meta.get("tool")
            except Exception as e:
                try:
                    expected = isinstance(e, gcmd.error)
                except TypeError:
                    expected = False
                if not expected:
                    logging.exception("indx_auto_pa: INDX_FLOW_TEMPS at %s C", temp)
                row["error"] = str(e)
                gcmd.respond_info(T("INDX_FLOW_TEMPS : %.0f °C non mesuré (%s)") % (temp, e))
            rows.append(row)
        self._park_offset = None
        chosen, why = choose_temp(rows, target)
        proposals = propose_temps(rows, target)
        if choice:
            pr = next((x for x in proposals if x["key"] == choice and x.get("temp") is not None), None)
            if pr is not None:
                chosen = next(r for r in rows if r["temp"] == pr["temp"] and not r.get("error"))
                why = "%s : %s" % (T(PROPOSAL_LABELS[choice]), pr["why"])
        lines = [T("INDX_FLOW_TEMPS %s : débit max par température") % (fil["filament"] or "")]
        for r in rows:
            if r.get("error"):
                lines.append(T("  %3.0f °C : non mesuré") % r["temp"])
                continue
            lines.append(T("  %3.0f °C : %s%s") % (
                r["temp"], ("> %.1f" if r["above_range"] else "%.1f") % r["max_flow"]
                + T(" mm³/s conseillés") if r.get("max_flow") is not None else "-",
                T(" (limite %.1f, %s)") % (r["limit"], r["source"]) if r.get("limit") else ""))
        if chosen is None:
            lines.append(T("  => aucune température mesurée"))
        else:
            lines.append(T("  => %.0f °C : %s") % (chosen["temp"], why))
            warn = pf.range_warning(self.profiles.get(fil["profile"]) if fil["profile"] else None,
                                    chosen["temp"])
            if warn:
                lines.append(T("  Attention : %s.") % warn)
            lines.append(T("  Ce choix ne regarde que la fusion : à vérifier sur une pièce (tenue "
                         "entre couches, surplombs, brillance). Le K se mesure à la température "
                         "retenue."))
        if proposals:
            lines.append(T("  Propositions :"))
            for pr in proposals:
                lines.append(T("    %s : %s") % (T(PROPOSAL_LABELS[pr["key"]]), (
                    T("%.0f °C, %s mm³/s, parois extérieures %s mm³/s (%s)") % (
                        pr["temp"], ("> %.1f" if pr["above_range"] else "%.1f") % pr["max_flow"],
                        "%.1f" % pr["external"] if pr.get("external") is not None else "-",
                        pr["why"]) if pr.get("temp") is not None else pr["why"])))
        applied = None
        name = fil["profile"]
        if save_profile and name and chosen is not None:
            try:
                self.profiles.record_temps(name, rows, chosen["temp"], target=target,
                                           material=fil["material"], apply=apply_, nozzle=fil["nozzle"])
                if apply_:
                    applied = chosen["temp"]
                if apply_ and chosen.get("max_flow") is not None and not chosen["above_range"]:
                    self.profiles.record_flow(name, chosen["max_flow"], temp=chosen["temp"],
                                              material=fil["material"], nozzle=fil["nozzle"],
                                              limit=chosen.get("limit"), result=chosen.get("result"),
                                              external=chosen.get("external"))
                lines.append(T("  Profil %s : %s") % (
                    name, (T("température %.0f °C et débit max enregistrés") % chosen["temp"])
                    if apply_ else T("mesures enregistrées, température inchangée (APPLY=0)"))
                    + self._nozzle_line(name, fil["nozzle"]))
            except (ValueError, OSError) as e:
                lines.append(T("  Profil %s non enregistré : %s") % (name, e))
        sid = None
        try:
            sid = self._save_temps(fil, rows, chosen, why, target, proposals, applied)
            lines.append(T("  Rapport de la série : %s") % os.path.join(self.results_dir, sid + ".html"))
            if not apply_ and chosen is not None and fil["profile"]:
                lines.append(T("  Température à choisir (dans l'interface, ou ici) : "
                               "INDX_FLOW_TEMPS_USE ID=%s TEMP=<°C>") % sid)
            if save_profile and name and chosen is not None:
                self.profiles.set_temps_result(name, sid)
        except Exception:
            logging.exception("indx_auto_pa: failed to save the INDX_FLOW_TEMPS report")
        gcmd.respond_info("\n".join(lines))
        self._last_temps = {"filament": fil["filament"], "target": target, "result": sid,
                            "rows": [{k: v for k, v in r.items() if k not in ("levels", "notes", "fit")}
                                     for r in rows],
                            "chosen": chosen["temp"] if chosen else None,
                            "created": time.strftime("%Y-%m-%d %H:%M:%S")}
        if run_pa and chosen is not None:
            self.gcode.run_script_from_command(
                "INDX_AUTO_PA%s TEMP=%.0f" % (
                    (T(" FILAMENT=%s") % fil["filament"]) if fil["filament"] else "", chosen["temp"]))

    cmd_INDX_FLOW_TEMPS_USE_help = (
        T("Met dans le profil une température d'une série INDX_FLOW_TEMPS, avec son "
        "débit max. ID=<série> TEMP=<°C>"))

    def cmd_INDX_FLOW_TEMPS_USE(self, gcmd):
        sid = gcmd.get("ID", "").strip()
        if not sid.startswith("temps_") or not _RESULT_ID_RE.search(sid) or "/" in sid:
            raise gcmd.error(T("INDX_FLOW_TEMPS_USE : ID=%s n'est pas une série de températures") % sid)
        temp = gcmd.get_float("TEMP", minval=150.0, maxval=350.0)
        try:
            with open(os.path.join(self.results_dir, sid + ".json"), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            raise gcmd.error(T("INDX_FLOW_TEMPS_USE : %s illisible (%s)") % (sid, e))
        name = data.get("profile")
        if not name:
            raise gcmd.error(T("INDX_FLOW_TEMPS_USE : cette série n'a pas de profil de filament"))
        row = next((r for r in data.get("rows") or []
                    if r.get("temp") is not None and abs(r["temp"] - temp) < 0.5 and not r.get("error")), None)
        if row is None:
            raise gcmd.error(T("INDX_FLOW_TEMPS_USE : %.0f °C n'a pas été mesuré dans cette série") % temp)
        try:
            self.profiles.use_temp(name, row["temp"], result=sid, material=data.get("material"))
            msg = T("Profil %s : %.0f °C") % (name, row["temp"])
            if row.get("max_flow") is not None and not row.get("above_range"):
                self.profiles.record_flow(name, row["max_flow"], temp=row["temp"],
                                          material=data.get("material"), nozzle=data.get("nozzle"),
                                          limit=row.get("limit"), result=row.get("result"),
                                          external=row.get("external"))
                msg += T(", débit max %.1f mm³/s") % row["max_flow"]
                if row.get("external") is not None:
                    msg += T(", parois extérieures %.1f mm³/s") % row["external"]
        except (ValueError, OSError) as e:
            raise gcmd.error(T("INDX_FLOW_TEMPS_USE : %s") % e)
        data["applied"] = row["temp"]
        try:
            _atomic_write(os.path.join(self.results_dir, sid + ".json"),
                          json.dumps(data, indent=1, default=_json_default, ensure_ascii=False))
        except OSError:
            logging.exception("indx_auto_pa: failed to update %s", sid)
        warn = pf.range_warning(self.profiles.get(name), row["temp"])
        gcmd.respond_info(msg + ((T(". Attention : %s.") % warn) if warn else "")
                          + T(". Le K se mesure à cette température."))

    def _save_temps(self, fil, rows, chosen, why, target, proposals=(), applied=None):
        """One report for the whole INDX_FLOW_TEMPS series: <id>.json (kind
        flow_temps, with each temperature's levels so it stands alone),
        <id>.csv (every level of every temperature) and <id>.html."""
        os.makedirs(self.results_dir, exist_ok=True)
        sid = "temps_%s_%s" % (_slug(fil["filament"]), time.strftime("%Y%m%d-%H%M%S"))
        base = os.path.join(self.results_dir, sid)
        tools = [r.get("tool") for r in rows if r.get("tool") is not None]
        data = {
            "id": sid, "kind": "flow_temps", "filament": fil["filament"],
            "profile": fil["profile"], "material": fil["material"], "nozzle": fil["nozzle"],
            "tool": tools[0] if tools else None,
            "temps": [r["temp"] for r in rows], "temp": chosen["temp"] if chosen else None,
            "chosen": chosen["temp"] if chosen else None, "why": why, "target": target,
            "max_flow": chosen.get("max_flow") if chosen else None,
            "external": chosen.get("external") if chosen else None,
            "above_range": bool(chosen.get("above_range")) if chosen else False,
            "proposals": list(proposals), "applied": applied,
            "rows": rows, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        data = _nonan(data)
        _atomic_write(base + ".json", json.dumps(data, indent=1, default=_json_default,
                                                 ensure_ascii=False))
        lines = [T("temp_c;flow_mm3s;force_mean_g;force_std_g;fit_g;temp_mean;power_mean;"
                   "model_gap_c;used")]
        for r in rows:
            lv = r.get("levels") or {}
            for i, q in enumerate(lv.get("flow") or []):
                lines.append(";".join(_fmt(v) for v in (
                    r["temp"], q, lv["force_mean"][i], lv["force_std"][i], lv["fit"][i],
                    lv["temp_mean"][i], lv["power_mean"][i], (lv.get("model_gap") or [None] * (i + 1))[i],
                    1 if lv["used"][i] else 0)))
        _atomic_write(base + ".csv", "\n".join(lines) + "\n")
        _atomic_write(base + ".html", rp.build_temps_html(data))
        self._prune()
        return sid

    # -- INDX_RETRACT_TEST ---------------------------------------------------
    cmd_INDX_RETRACT_TEST_help = (
        T("Mesure avec la cellule de charge la rétraction qui fait tomber la pression "
        "dans la buse. TEMP= FILAMENT= FLOW=<mm³/s> LENGTHS=0,0.2,0.4,... SPEED=<mm/s> "
        "HOLD=<s> THRESHOLD=<%>"))

    @_cools("INDX_RETRACT_TEST")
    def cmd_INDX_RETRACT_TEST(self, gcmd):
        import numpy as np

        lc = self._get_load_cell(gcmd)
        sensor_delay = self._sensor_delay()
        toolhead = self.printer.lookup_object("toolhead")
        active = self._preflight(gcmd, "INDX_RETRACT_TEST")
        fil = self._resolve_filament(gcmd, "INDX_RETRACT_TEST")
        flow = gcmd.get_float("FLOW", 10.0, above=0.5, maxval=40.0)
        raw = gcmd.get("LENGTHS", "0,0.2,0.4,0.6,0.8,1.0,1.2,1.6,2.0")
        try:
            lengths = sorted({round(float(x), 3) for x in raw.replace(";", ",").split(",")
                              if x.strip()})
        except ValueError:
            raise gcmd.error(T("INDX_RETRACT_TEST : LENGTHS=0,0.2,0.4 (des mm séparés par des "
                             "virgules)"))
        if len(lengths) < 3 or lengths[0] < 0.0 or lengths[-1] > 8.0:
            raise gcmd.error(T("INDX_RETRACT_TEST : au moins 3 longueurs, de 0 à 8 mm"))
        speed = gcmd.get_float("SPEED", 35.0, minval=5.0, maxval=120.0)
        hold = gcmd.get_float("HOLD", 1.0, minval=0.5, maxval=5.0)
        ext = gcmd.get_float("EXTRUDE", 2.5, minval=1.5, maxval=10.0)
        threshold = gcmd.get_float("THRESHOLD", 5.0, minval=1.0, maxval=50.0)
        save_profile = bool(gcmd.get_int("SAVE_PROFILE", 1, minval=0, maxval=1))
        extruder = toolhead.get_extruder()
        area = getattr(extruder, "filament_area", math.pi * 0.875 ** 2)
        feed = flow / area
        warmup = 3.0
        total_mm = feed * (warmup + ext * len(lengths))
        if total_mm > self.maxfilament:
            raise gcmd.error(T("INDX_RETRACT_TEST : %.0f mm de filament (> maxfilament)") % total_mm)
        duration = 1.5 + warmup + len(lengths) * (ext + hold + 2 * lengths[-1] / speed)
        temp, _amin, _amax = self._prepare(gcmd, fil["temp"], "INDX_RETRACT_TEST")
        gcmd.respond_info(
            T("INDX_RETRACT_TEST : %d longueurs de %.2f à %.2f mm à %.0f mm/s, extrusion à "
            "%.1f mm³/s, environ %.0f s et %.0f mm de filament.") % (
                len(lengths), lengths[0], lengths[-1], speed, flow, duration, total_mm))
        fan_speed = None
        if self.printer.lookup_object("fan", None) is not None:
            fan_speed = float(self._status("fan").get("speed", 0.0))
            self.gcode.run_script_from_command("M106 S0")
        max_chunk = max(1.0, 0.95 * getattr(extruder, "max_e_dist", 50.0))

        def _extrude(dur):
            mm = feed * dur
            parts = max(1, int(math.ceil(mm / max_chunk)))
            for _ in range(parts):
                self.gcode.run_script_from_command("G1 E%.5f F%.3f" % (mm / parts, feed * 60.0))

        cycles = []
        self._set_busy("retract", duration)
        self._live_start(lc, "retract")
        collector = lc.get_collector()
        samples, errs = [], 0
        try:
            self.gcode.run_script_from_command("M83")
            toolhead.wait_moves()
            t0 = toolhead.get_last_move_time()
            collector.start_collecting(min_time=t0)
            # no-flow tare: the hot nozzle at rest, before any push
            toolhead.dwell(1.5)
            tare_end = toolhead.get_last_move_time()
            _extrude(warmup)
            for length in lengths:
                c = rt.RetractCycle(length=length)
                toolhead.register_lookahead_callback(
                    lambda pt, c=c: setattr(c, "ext_start", pt - t0))
                _extrude(ext)
                toolhead.register_lookahead_callback(
                    lambda pt, c=c: setattr(c, "ret_start", pt - t0))
                if length > 0:
                    self.gcode.run_script_from_command("G1 E-%.4f F%.1f" % (length, speed * 60.0))
                toolhead.register_lookahead_callback(
                    lambda pt, c=c: setattr(c, "hold_start", pt - t0))
                toolhead.dwell(hold)
                toolhead.register_lookahead_callback(
                    lambda pt, c=c: setattr(c, "deret_start", pt - t0))
                if length > 0:
                    self.gcode.run_script_from_command("G1 E%.4f F%.1f" % (length, speed * 60.0))
                cycles.append(c)
            t_end = toolhead.get_last_move_time()
            samples, errs = collector.collect_until(t_end)
        finally:
            self._live_stop()
            try:
                if collector.is_started:
                    collector.stop_collecting()
            except Exception:
                logging.exception("indx_auto_pa: collector release failed")
            try:
                if fan_speed is not None:
                    self.gcode.run_script_from_command("M106 S%.0f" % (fan_speed * 255.0))
            except Exception:
                logging.exception("indx_auto_pa: failed to restore the fan")
            self._activity = {"state": "idle"}
        t_rel, force = self._samples_to_arrays(samples, t0)
        if len(t_rel) < 100:
            raise gcmd.error(T("INDX_RETRACT_TEST : presque aucun échantillon de la cellule de "
                             "charge (%d, erreurs=%s)") % (len(t_rel), errs))
        try:
            res = rt.analyse_retract(t_rel, force, (tare_end - t0 - 1.2, tare_end - t0 - 0.2),
                                     cycles, hold, threshold_pct=threshold,
                                     sensor_delay=sensor_delay)
        except ValueError as e:
            raise gcmd.error(T("INDX_RETRACT_TEST : %s") % e)
        meta = {
            "kind": "retract", "filament": fil["filament"], "temp": temp, "tool": active,
            "profile": fil["profile"], "material": fil["material"], "nozzle": fil["nozzle"],
            "flow": flow, "speed": speed, "hold": hold, "extrude": ext, "threshold": threshold,
            "sensor_delay": sensor_delay, "filament_mm": total_mm, "errors": str(errs),
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        rid = None
        try:
            rid = self._save_retract(res, meta, t_rel, force)
        except Exception:
            logging.exception("indx_auto_pa: failed to save the retraction results")
        lines = [T("INDX_RETRACT_TEST %s, %.0f °C, %.1f mm³/s, rétraction à %.0f mm/s") % (
            fil["filament"] or T("(filament sans nom)"), temp, flow, speed)]
        lines.append(T("  rétraction   pression restante (juste après / fin de pause)   reprise"))
        for c in res.cycles:
            lines.append("  %6.2f mm   %5s %% / %5s %%%s" % (
                c.length, _pct(c.residual_pct), _pct(c.residual_late_pct),
                ("   %4.0f ms" % c.rise_ms) if c.rise_ms is not None else ""))
        if res.recommended is not None:
            lines.append(T("  => rétraction conseillée : %.2f mm (pression sous %.0f %% de celle "
                         "d'extrusion)") % (res.recommended, threshold))
            lines.append(T("  Mesurée dans l'air : un bon point de départ, à vérifier avec le "
                         "test de rétraction d'Orca (fils entre les tours)."))
        for n in res.notes:
            lines.append(T("  note : %s") % n)
        name = fil["profile"]
        if save_profile and name and res.recommended is not None:
            try:
                self.profiles.record_retract(name, res.recommended, speed=speed, temp=temp,
                                             material=fil["material"], nozzle=fil["nozzle"],
                                             result=rid)
                lines.append(T("  Profil %s : rétraction %.2f mm enregistrée") % (name, res.recommended)
                             + self._nozzle_line(name, fil["nozzle"]))
            except (ValueError, OSError) as e:
                lines.append(T("  Profil %s non enregistré : %s") % (name, e))
        if rid:
            lines.append(T("  Détail : %s/%s.csv") % (os.path.basename(self.results_dir.rstrip("/")), rid))
        gcmd.respond_info("\n".join(lines))
        self._last_retract = {"id": rid, "recommended": res.recommended,
                              "above_range": res.above_range, "filament": fil["filament"],
                              "temp": temp, "created": meta["created"]}
        return res, meta, rid

    def _save_retract(self, res, meta, t_rel, force):
        import numpy as np

        os.makedirs(self.results_dir, exist_ok=True)
        rid = "retract_%s_%dC_%s" % (_slug(meta["filament"]), round(meta["temp"] or 0),
                                     time.strftime("%Y%m%d-%H%M%S"))
        base = os.path.join(self.results_dir, rid)
        summary = dict(meta)
        summary.update({
            "id": rid, "recommended": res.recommended, "above_range": res.above_range,
            "tare": res.tare, "sign": res.sign, "noise": res.noise, "notes": res.notes,
            "cycles": [dict(vars(c)) for c in res.cycles]})
        _atomic_write(base + ".json", json.dumps(_nonan(summary), indent=1,
                                                 default=_json_default, ensure_ascii=False))
        rows = ["length_mm;steady_g;residual_g;residual_pct;residual_late_pct;restart_ms"]
        for c in res.cycles:
            rows.append(";".join(_fmt(v) for v in (c.length, c.steady, c.residual,
                                                     c.residual_pct, c.residual_late_pct,
                                                     c.rise_ms)))
        _atomic_write(base + ".csv", "\n".join(rows) + "\n")
        tmp = base + ".tmp.npz"
        np.savez_compressed(tmp, t=np.asarray(t_rel, dtype=np.float32),
                            force=np.asarray(force, dtype=np.float32))
        os.replace(tmp, base + ".npz")
        self._prune()
        return rid

    # -- filament profiles ---------------------------------------------------
    cmd_INDX_AUTO_PA_PROFILE_help = (
        T("Profils de filament d'Auto PA. Sans paramètre : la liste. NAME= [K=] "
        "[MAX_FLOW=] [FLOW_RATIO=] [RETRACT=] [RETRACT_SPEED=] [TEMP=] [MATERIAL=] [NOZZLE=] [NOTE=] crée ou modifie ; marque : "
        "[BRAND=] [PRODUCT=] [TEMP_MIN=] [TEMP_MAX=] [BED_MIN=] [BED_MAX=] [DENSITY=] "
        "[OFD=] [ORCA=] ; [KNOWN_K=] le K validé à l'impression ; NAME= DELETE=1 supprime, "
        "NAME= CLEAR=PA|FLOW|FLOW_RATIO|RETRACT|BRAND|KNOWN_K|PA_MODEL efface"))

    def cmd_INDX_AUTO_PA_PROFILE(self, gcmd):
        raw = gcmd.get("NAME", "").strip()
        if not raw:
            gcmd.respond_info(self._profiles_text())
            return
        name = pf.clean_name(raw)
        if not name:
            raise gcmd.error(T("INDX_AUTO_PA_PROFILE : NAME=%s : un mot, lettres, chiffres, "
                             "_ - + . (40 au plus)") % raw)
        if gcmd.get_int("DELETE", 0, minval=0, maxval=1):
            if not self.profiles.delete(name):
                raise gcmd.error(T("INDX_AUTO_PA_PROFILE : pas de profil %s") % name)
            gcmd.respond_info(T("INDX_AUTO_PA : profil %s supprimé") % name)
            return
        clear = gcmd.get("CLEAR", "").strip().upper()
        if clear not in ("", "PA", "FLOW", "FLOW_RATIO", "RETRACT", "BRAND", "KNOWN_K",
                         "PA_MODEL", "ALL"):
            raise gcmd.error(T("INDX_AUTO_PA_PROFILE : CLEAR=PA, FLOW, FLOW_RATIO, RETRACT, "
                               "BRAND, KNOWN_K, PA_MODEL ou ALL"))
        known = gcmd.get_float("KNOWN_K", None, minval=0.001, maxval=2.0)
        note = gcmd.get("NOTE", None)
        brand = self._brand_params(gcmd)
        try:
            p = self.profiles.edit(
                name, material=gcmd.get("MATERIAL", None),
                temp=gcmd.get_float("TEMP", None, minval=150.0, maxval=350.0),
                nozzle=gcmd.get_float("NOZZLE", None, minval=0.1, maxval=2.0),
                note=note,
                k=gcmd.get_float("K", None, minval=0.0, maxval=2.0),
                max_flow=gcmd.get_float("MAX_FLOW", None, above=0.0, maxval=200.0),
                clear_pa=clear in ("PA", "ALL"), clear_flow=clear in ("FLOW", "ALL"),
                clear_brand=clear in ("BRAND", "ALL"),
                flow_ratio=gcmd.get_float("FLOW_RATIO", None, minval=0.5, maxval=1.5),
                clear_flow_ratio=clear in ("FLOW_RATIO", "ALL"),
                retract=gcmd.get_float("RETRACT", None, minval=0.0, maxval=10.0),
                retract_speed=gcmd.get_float("RETRACT_SPEED", None, minval=5.0, maxval=150.0),
                clear_retract=clear in ("RETRACT", "ALL"),
                clear_pa_model=clear in ("PA_MODEL", "ALL"))
            if brand:
                p = self.profiles.set_brand(name, **brand)
            if clear in ("KNOWN_K", "ALL"):
                p = self.profiles.clear_known_k(name)
        except ValueError as e:
            raise gcmd.error(T("INDX_AUTO_PA_PROFILE : %s") % e)
        extra = []
        if known is not None:
            p, line = self._record_known(name, known)
            extra.append(line)
        lines = [T("INDX_AUTO_PA : profil ") + self._profile_line(p)] + extra
        warn = pf.range_warning(p, p.get("temp"))
        if warn:
            lines.append(T("  Attention : %s.") % warn)
        gcmd.respond_info("\n".join(lines))

    def _record_known(self, name, known):
        """KNOWN_K: the K validated on a print, paired with the profile's last
        measurement (its estimates) for the calibration."""
        p = self.profiles.get(name) or {}
        pa = p.get("pa") or {}
        prev = p.get("known_k") or {}
        if pa.get("source") == "impression" and prev:
            rid, measured, est = prev.get("result"), prev.get("measured"), prev.get("estimates")
        else:
            rid = pa.get("result") if pa.get("source", "mesure") == "mesure" else None
            measured, est = None, None
            if rid and _RESULT_ID_RE.search(rid):
                try:
                    with open(os.path.join(self.results_dir, rid + ".json"), encoding="utf-8") as f:
                        data = json.load(f)
                    measured = data.get("k_measured") or data.get("k_opt")
                    est = data.get("estimates")
                except (OSError, ValueError):
                    rid = None
        p = self.profiles.record_known_k(name, known, measured=measured, estimates=est,
                                         result=rid, temp=pa.get("temp"))
        if measured:
            return p, (T("  K validé %.4f, mesuré %.4f (%+.0f %%) : il sert au recalage "
                         "(INDX_AUTO_PA_CALIBRATE)") % (known, measured,
                                                         100.0 * (measured - known) / known))
        return p, T("  K validé %.4f : pas de mesure à comparer, il ne sert pas au recalage") % known

    def _brand_params(self, gcmd):
        """BRAND= PRODUCT= TEMP_MIN= TEMP_MAX= BED_MIN= BED_MAX= DENSITY= OFD=
        ORCA= of INDX_AUTO_PA_PROFILE (an empty value clears the field)."""
        out = {}
        for key, field in (("BRAND", "brand"), ("PRODUCT", "product"), ("OFD", "ofd"),
                           ("ORCA", "orca")):
            v = gcmd.get(key, None)
            if v is not None:
                v = v.strip().replace(";", "").replace("#", "").replace("*", "")[:80]
                out[field] = v
        for key, field, lo, hi in (("TEMP_MIN", "temp_min", 100.0, 450.0),
                                   ("TEMP_MAX", "temp_max", 100.0, 450.0),
                                   ("BED_MIN", "bed_min", 0.0, 150.0),
                                   ("BED_MAX", "bed_max", 0.0, 150.0),
                                   ("DENSITY", "density", 0.5, 3.0)):
            raw = gcmd.get(key, None)
            if raw is None:
                continue
            if raw.strip() == "":
                out[field] = ""
            else:
                out[field] = gcmd.get_float(key, minval=lo, maxval=hi)
        return out

    cmd_INDX_AUTO_PA_USE_help = (
        T("Applique le K du profil du filament (NAME=, sinon le filament chargé dans "
        "l'outil sur la tête) avec SET_PRESSURE_ADVANCE. QUIET=1 : sans profil, "
        "ne rien changer sans erreur"))

    def cmd_INDX_AUTO_PA_USE(self, gcmd):
        raw = gcmd.get("NAME", "").strip()
        quiet = gcmd.get_int("QUIET", 0, minval=0, maxval=1)
        loaded = self._loaded()
        name = pf.clean_name(raw) if raw else None
        material = None if raw else loaded.get("material")
        p = self.profiles.find(name=name, material=material)
        what = name or (material and T("%s (chargé dans T%d)") % (material, loaded["tool"]))
        k = (p.get("pa") or {}).get("k") if p else None
        if k is None:
            msg = (T("INDX_AUTO_PA_USE : %s") % (
                T("pas de profil avec un K pour %s") % what if what else
                T("pas de filament chargé connu de l'INDX : donne NAME=")))
            if quiet:
                gcmd.respond_info(msg + T(", rien changé"))
                return
            raise gcmd.error(msg)
        k = float(k)
        self.gcode.run_script_from_command("SET_PRESSURE_ADVANCE ADVANCE=%.4f" % k)
        gcmd.respond_info(T("INDX_AUTO_PA : profil %s, SET_PRESSURE_ADVANCE ADVANCE=%.4f")
                          % (p["name"], k))

    # -- INDX_FILAMENT_HEAT --------------------------------------------------
    cmd_INDX_FILAMENT_HEAT_help = (
        T("Mesure la capacité thermique du filament chargé, pour le modèle de chauffe de "
        "Kalico (LOAD_FILAMENT MEASURE=1 de l'INDX), et la garde dans le profil. FILAMENT= "
        "TEMP=<°C>. RESTORE=1 : remet la valeur gardée, sans rien chauffer"))

    def cmd_INDX_FILAMENT_HEAT(self, gcmd):
        if gcmd.get_int("RESTORE", 0, minval=0, maxval=1):
            return self._heat_restore(gcmd)
        return self._heat_measure(gcmd)

    def _heat_restore(self, gcmd):
        """The profile's measured value back on the tool: every load sets the
        preset's again. Nothing moves, nothing heats."""
        cmd = "INDX_FILAMENT_HEAT"
        loaded = self._loaded()
        if not loaded:
            raise gcmd.error(T("%s : aucun outil sur la tête") % cmd)
        raw = gcmd.get("FILAMENT", "").strip()
        name = pf.clean_name(raw) if raw else None
        prof = self.profiles.find(name=name, material=None if raw else loaded.get("material"))
        dhc = ((prof or {}).get("heat") or {}).get("dhc")
        if not dhc:
            raise gcmd.error(T("%s : pas de valeur mesurée dans le profil %s") % (cmd, name or "-"))
        self.gcode.run_script_from_command(
            "SET_TOOL_FILAMENT TOOL=%d DENSITY=1.0 HEAT_CAPACITY=%.4f" % (loaded["tool"], float(dhc)))
        gcmd.respond_info(T("%s : valeur du profil %s remise pour T%d (%.3f J/cm³/K)")
                          % (cmd, prof["name"], loaded["tool"], float(dhc)))

    @_cools("INDX_FILAMENT_HEAT")
    def _heat_measure(self, gcmd):
        cmd = "INDX_FILAMENT_HEAT"
        if self._status("print_stats").get("state") == "paused":
            raise gcmd.error(T("%s : impossible pendant une impression en pause") % cmd)
        active = self._preflight(gcmd, cmd)
        if self.printer.lookup_object("gcode_macro LOAD_FILAMENT", None) is None or active is None:
            raise gcmd.error(T("%s : la macro LOAD_FILAMENT de l'INDX Suite est nécessaire") % cmd)
        fil = self._resolve_filament(gcmd, cmd)
        before = self._loaded()
        # the material INDX records stays the one it has: LOAD_FILAMENT
        # writes TYPE= (and COLOR=) again
        kind = before.get("material") or fil["material"]
        temp = fil["temp"]
        if temp is None:
            ext = self.printer.lookup_object("toolhead").get_extruder()
            temp = ext.get_status(self.reactor.monotonic()).get("target") or None
        if not kind or temp is None:
            raise gcmd.error(T("%s : donne FILAMENT= et TEMP=<température du filament>") % cmd)
        color = re.sub(r"[^0-9A-Fa-f]", "", before.get("color") or "")
        script = "LOAD_FILAMENT TOOL=%d TYPE=%s TEMP=%.0f MEASURE=1" % (active, kind, temp)
        if len(color) == 6:
            script += " COLOR=" + color
        gcmd.respond_info("%s : %s" % (cmd, script))
        self._set_busy("filament_heat")
        try:
            self.gcode.run_script_from_command(script)
        finally:
            self._activity = {"state": "idle"}
        after = self._loaded()
        if after.get("heat") != "measured":
            raise gcmd.error(T("%s : l'INDX n'a pas enregistré de valeur mesurée (voir la console)") % cmd)
        gcmd.respond_info(T("%s : %.3f J/cm³/K mesurés pour T%d (avant : %s)") % (
            cmd, after["dhc"], active, "%.3f" % before["dhc"] if before.get("dhc") else "-"))
        name = fil["profile"]
        if name and gcmd.get_int("SAVE_PROFILE", 1, minval=0, maxval=1):
            try:
                self.profiles.record_heat(name, after["dhc"], temp=temp, material=fil["material"],
                                          preset=before.get("dhc") if before.get("heat") == "preset" else None)
                gcmd.respond_info(T("Profil %s enregistré") % name)
            except (ValueError, OSError) as e:
                gcmd.respond_info(T("  Profil %s non enregistré : %s") % (name, e))

    # -- INDX_AUTO_PA_LANGUAGE -----------------------------------------------
    def cmd_INDX_AUTO_PA_LANGUAGE(self, gcmd):
        lang = gcmd.get("LANG", "").strip().lower()
        if not lang:
            gcmd.respond_info("INDX_AUTO_PA_LANGUAGE: %s (LANG=fr|en)" % I18N.language())
            return
        if lang not in ("fr", "en"):
            raise gcmd.error("INDX_AUTO_PA_LANGUAGE: LANG=fr or LANG=en")
        try:
            I18N.set_language(lang)
        except (OSError, ValueError) as e:
            raise gcmd.error("INDX_AUTO_PA_LANGUAGE: %s" % e)
        gcmd.respond_info({"fr": "INDX_AUTO_PA : messages en français",
                           "en": "INDX_AUTO_PA: messages in English"}[lang])

    # -- INDX_FLOW_RATIO_TEST ------------------------------------------------
    cmd_INDX_FLOW_RATIO_TEST_help = (
        "Prépare le test de flow ratio d'un filament (blocs à flow ratio croissant, comme le "
        "test d'Orca) dans le dossier des G-code, avec les réglages du dernier G-code d'Orca. "
        "FILAMENT= TEMP= BED= CENTER= STEP=0.01 COUNT=11 FROM=<G-code> PRINT=1 ; puis "
        "PICK=<n° du bloc le plus lisse>")

    def _latest_orca(self, nozzle=None):
        """The newest Orca G-code in the G-code folder (its settings), or None;
        with nozzle, the newest one sliced for that nozzle if there is one."""
        root = self._gcodes_dir()
        if not root or not os.path.isdir(root):
            return None, None
        files = []
        for d, _dirs, names in os.walk(root):
            for n in names:
                if n.lower().endswith(".gcode") and not n.startswith("indx_flow_ratio"):
                    p = os.path.join(d, n)
                    try:
                        files.append((os.path.getmtime(p), p))
                    except OSError:
                        pass
        first = (None, None)
        for _, p in sorted(files, reverse=True)[:25]:
            try:
                info = sl.read_gcode(p)
            except (OSError, ValueError):
                continue
            if info.get("block") and "orca" in str(info.get("slicer") or "").lower() \
                    and sl.value(info["settings"], "machine_start_gcode"):
                nd = sl.number(info["settings"], "nozzle_diameter")
                if not nozzle or (nd and abs(nd - nozzle) <= 0.01):
                    return info, p
                if first[0] is None:
                    first = (info, p)
        return first

    def _pasted(self, which):
        """The start / end G-code pasted from Orca in the web page
        (config/indx_auto_pa/orca_start.gcode, orca_end.gcode), or ''."""
        try:
            with open(os.path.join(self.results_dir, "orca_%s.gcode" % which), encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return ""

    def _flow_templates(self, settings, path):
        """(start, end, where each comes from): the [indx_auto_pa] options,
        else what was pasted in the page, else the newest Orca G-code."""
        root = self._gcodes_dir()
        src_file = os.path.relpath(path, root) if path and root and path.startswith(root) else None
        out = []
        for which, opt in (("start", self.flow_test_start), ("end", self.flow_test_end)):
            if opt.strip():
                out.append((opt, "option"))
            elif self._pasted(which):
                out.append((self._pasted(which), "pasted"))
            else:
                tpl = (sl.value(settings, "machine_%s_gcode" % which) or "").replace("\\n", "\n")
                out.append((tpl, src_file if tpl else None))
        return out[0][0], out[1][0], out[0][1], out[1][1]

    def _nozzle_line(self, name, nozzle):
        """A warning line when a measurement's nozzle is not the profile's."""
        p = self.profiles.get(name) or {}
        if not pf.nozzle_differs(p, nozzle):
            return ""
        return "\n" + T("  Attention : mesuré avec une buse de %.2g mm, le profil %s est pour une buse "
                         "de %.2g mm. Pour une autre buse, crée un profil à part (par exemple %s_%s).") % (
            float(nozzle), name, float(p["nozzle"]), name, ("%.2g" % float(nozzle)).replace(".", ""))

    def _flow_test_area(self, settings):
        area = ft.bed_area(settings)
        if area:
            return area
        th = self._status("toolhead")
        lo, hi = th.get("axis_minimum"), th.get("axis_maximum")
        if lo and hi:
            return float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])
        return 0.0, 0.0, 300.0, 300.0

    def cmd_INDX_FLOW_RATIO_TEST(self, gcmd):
        raw = gcmd.get("FILAMENT", "").strip()
        loaded = self._loaded()
        name = pf.clean_name(raw) if raw else (loaded.get("material") or None)
        if raw and not name:
            raise gcmd.error(T("%s : FILAMENT=%s : un mot, lettres, chiffres, _ - + . "
                             "(40 au plus)") % ("INDX_FLOW_RATIO_TEST", raw))
        if not name:
            raise gcmd.error(T("INDX_FLOW_RATIO_TEST : donne FILAMENT="))
        prof = self.profiles.get(name)
        pick = gcmd.get_int("PICK", None, minval=1, maxval=15)
        if pick is not None:
            test = (prof or {}).get("flow_test") or {}
            blocks = test.get("blocks") or []
            if not blocks:
                raise gcmd.error(T("INDX_FLOW_RATIO_TEST : pas de test préparé pour %s") % name)
            if pick > len(blocks):
                raise gcmd.error(T("INDX_FLOW_RATIO_TEST : le test a %d blocs") % len(blocks))
            value = blocks[pick - 1]["ratio"]
            self.profiles.record_flow_ratio(name, value, block=pick, test=test.get("file"),
                                            temp=test.get("temp"))
            gcmd.respond_info(T("Profil %s : flow ratio %.3f enregistré (bloc %d).") % (name, value, pick))
            step = test.get("step") or 0
            if step > 0.0055:
                gcmd.respond_info(T("Pour affiner : INDX_FLOW_RATIO_TEST FILAMENT=%s CENTER=%.3f "
                                    "STEP=0.005 COUNT=9") % (name, value))
            if pick in (1, len(blocks)):
                gcmd.respond_info(T("Attention : c'est un bloc du bord. Le meilleur peut être au-delà : "
                                    "refais le test centré sur %.3f.") % value)
            return
        if gcmd.get_int("INFO", 0, minval=0, maxval=1):
            # what the test would use, for the web page's dialog
            src = gcmd.get("FROM", "").strip()
            info, path = (sl.read_gcode(self._check_path(gcmd, src)), self._check_path(gcmd, src)) \
                if src else self._latest_orca()
            start_tpl, end_tpl, start_src, end_src = self._flow_templates((info or {}).get("settings") or {}, path)
            self._flow_info = {"filament": name, "start": start_tpl, "end": end_tpl,
                               "start_source": start_src, "end_source": end_src,
                               "pasted": bool(self._pasted("start") or self._pasted("end")),
                               "nonce": gcmd.get("NONCE", "")}
            gcmd.respond_info(T("INDX_FLOW_RATIO_TEST : démarrage %s, fin %s") % (
                start_src or T("aucun"), end_src or T("aucune")))
            return
        do_print = gcmd.get_int("PRINT", 0, minval=0, maxval=1)
        if do_print and self._status("print_stats").get("state") in ("printing", "paused"):
            raise gcmd.error(T("INDX_FLOW_RATIO_TEST : une impression est en cours"))
        material = (prof or {}).get("material") or name
        # the nozzle: the profile's, else the tool's
        nozzle = (prof or {}).get("nozzle") or loaded.get("nozzle")
        # the Orca settings: FROM=, else the newest Orca G-code (for this nozzle
        # if there is one)
        src = gcmd.get("FROM", "").strip()
        if src:
            path = self._check_path(gcmd, src)
            info = sl.read_gcode(path)
        else:
            info, path = self._latest_orca(float(nozzle) if nozzle else None)
        settings = dict((info or {}).get("settings") or {})
        file_nozzle = sl.number(settings, "nozzle_diameter")
        nozzle = float(nozzle or file_nozzle or 0.4)
        nozzle_note = None
        if file_nozzle and abs(file_nozzle - nozzle) > 0.01:
            # sliced for another nozzle: its speeds and start, line widths and
            # layer heights of Orca's defaults for this nozzle
            settings.update(ft.nozzle_widths(nozzle))
            nozzle_note = T("  Le G-code d'Orca est pour une buse de %.2g mm, le profil pour %.2g mm : largeurs "
                            "de ligne et hauteurs de couche par défaut d'Orca pour %.2g mm. Pour des valeurs "
                            "exactes, envoie à l'imprimante un G-code d'Orca tranché pour cette buse.") % (
                file_nozzle, nozzle, nozzle)
        # temperature: TEMP=, the profile, the load temperature, INDX's preset
        temp = gcmd.get_float("TEMP", None, minval=150.0, maxval=350.0)
        if temp is None and prof and prof.get("temp"):
            temp = float(prof["temp"])
        if temp is None and loaded.get("temp") and loaded.get("material") == material:
            temp = float(loaded["temp"])
        if temp is None:
            pre = self._indx_presets().get(material)
            if isinstance(pre, dict) and pre.get("temp"):
                temp = float(pre["temp"])
        if temp is None:
            raise gcmd.error(T("INDX_FLOW_RATIO_TEST : pas de température pour %s : donne TEMP=") % name)
        bed1, bed2, bed_why = ft.bed_temp(settings, material, prof)
        bed = gcmd.get_float("BED", None, minval=0.0, maxval=150.0)
        if bed is not None:
            bed1 = bed2 = bed
            bed_why = "BED="
        if bed1 is None:
            raise gcmd.error(T("INDX_FLOW_RATIO_TEST : pas de température de plateau pour %s : donne BED=") % material)
        # flow ratios around the current one
        center = gcmd.get_float("CENTER", None, minval=0.5, maxval=1.5)
        if center is None:
            fr = ((prof or {}).get("flow_ratio") or {}).get("value")
            if fr is None and sl.same_material(material, sl.value(settings, "filament_type")):
                fr = sl.number(settings, "filament_flow_ratio")
            center = float(fr) if fr else 1.0
        step = gcmd.get_float("STEP", 0.01, minval=0.002, maxval=0.05)
        count = gcmd.get_int("COUNT", 11, minval=3, maxval=15)
        rlist = ft.ratios(center, step, count)
        # start and end G-code: the options, else Orca's (rendered)
        start_tpl, end_tpl, start_src, end_src = self._flow_templates(settings, path)
        if not start_tpl.strip():
            raise gcmd.error(T("INDX_FLOW_RATIO_TEST : pas de G-code de démarrage : colle celui "
                             "d'Orca dans la page (Préparer le test), envoie une fois un G-code "
                             "d'Orca à l'imprimante, ou mets flow_test_start: dans [indx_auto_pa]"))
        pa = (prof or {}).get("pa") or {}
        k = pa.get("k")
        if k is None and str(sl.value(settings, "enable_pressure_advance")) in ("1", "true") \
                and sl.same_material(material, sl.value(settings, "filament_type")):
            k = sl.number(settings, "pressure_advance")
        rt = (prof or {}).get("retract") or {}
        over = {"nozzle_temperature_initial_layer": [temp], "nozzle_temperature": [temp],
                "first_layer_temperature": [temp], "temperature": [temp],
                "bed_temperature_initial_layer_single": bed1, "bed_temperature_initial_layer": [bed1],
                "bed_temperature": [bed2], "filament_type": [material],
                "filament_flow_ratio": [center], "nozzle_diameter": [nozzle],
                "total_layer_count": ft.LAYERS, "layer_num": ft.LAYERS, "max_layer_z": 1.0,
                "layer_z": 1.0}
        if rt.get("length") is not None:
            over["retraction_length"] = [rt["length"]]
        variables = ft.variables(settings, over)
        try:
            start = ft.render(start_tpl.replace("\\n", "\n"), variables)
            end = ft.render(end_tpl.replace("\\n", "\n"), variables)
        except ft.TemplateError as e:
            raise gcmd.error(T("INDX_FLOW_RATIO_TEST : le G-code de démarrage ou de fin d'Orca "
                             "utilise %s, que ce test ne sait pas remplacer. Colle dans la page un "
                             "démarrage sans cette expression, ou mets flow_test_start: (et "
                             "flow_test_end:) dans [indx_auto_pa]") % ("{%s}" % e))
        try:
            out = ft.generate({
                "name": name, "material": material, "temp": temp, "bed": bed1, "bed_other": bed2,
                "ratios": rlist, "k": k, "retract": rt.get("length"), "retract_speed": rt.get("speed"),
                "max_vol": sl.orca_max_vol((prof or {}).get("flow")), "settings": settings,
                "start": start, "end": end, "area": self._flow_test_area(settings),
                "fan": ft.DEFAULT_FAN.get(ft.material_key(material), 0.0)})
        except ValueError as e:
            raise gcmd.error("INDX_FLOW_RATIO_TEST : %s" % e)
        root = self._gcodes_dir()
        if not root:
            raise gcmd.error(T("INDX_FLOW_RATIO_TEST : pas de [virtual_sdcard] : dossier des G-code inconnu"))
        fname = "indx_flow_ratio_%s.gcode" % name
        dest = os.path.join(root, fname)
        tmp = dest + ".tmp"
        with open(tmp, "w") as f:
            f.write(out["gcode"])
        os.replace(tmp, dest)
        pfr = sl.number(settings, "print_flow_ratio")
        rec = {"file": fname, "ratios": rlist, "center": center, "step": step, "temp": temp,
               "bed": bed1, "blocks": out["blocks"], "area": out["area"], "start": out["start"],
               "time_s": out["time_s"], "filament_mm": out["filament_mm"], "widths": out["widths"],
               "from": os.path.relpath(path, root) if path and root and path.startswith(root) else None,
               "start_source": start_src, "end_source": end_src, "nozzle": nozzle, "picked": None}
        self.profiles.record_flow_test(name, rec, material=material)
        lines = [T("INDX_FLOW_RATIO_TEST %s : %s prêt dans le dossier des G-code") % (name, fname),
                 T("  %d blocs, flow ratio %s, environ %d min et %.1f m de filament") % (
                     len(rlist), " ".join("%d=%.3f" % (i + 1, r) for i, r in enumerate(rlist)),
                     max(1, round(out["time_s"] / 60.0)), out["filament_mm"] / 1000.0),
                 T("  buse %.0f °C, plateau %.0f °C (%s), K %s, réglages Orca de %s") % (
                     temp, bed1, bed_why, "%.4f" % k if k is not None else "–",
                     rec["from"] or T("aucun fichier (valeurs par défaut)")),
                 T("  démarrage (%s) : %s") % (
                     {"option": "flow_test_start", "pasted": T("collé dans la page")}.get(start_src, start_src),
                     out["start"]),
                 T("  Le bloc 1 a une languette, devant à gauche ; puis de gauche à droite, rangée "
                   "par rangée vers l'arrière."),
                 T("  Après l'impression : INDX_FLOW_RATIO_TEST FILAMENT=%s PICK=<n° du bloc le plus "
                   "lisse>") % name]
        if nozzle_note:
            lines.append(nozzle_note)
        if pfr and abs(pfr - 1.0) > 1e-6:
            lines.append(T("  Attention : le flow ratio du process d'Orca vaut %.3f ; la valeur choisie "
                           "suppose qu'il vaut 1.") % pfr)
        if not info:
            lines.append(T("  Pas de G-code d'Orca dans le dossier : largeurs et vitesses par défaut ; "
                           "la valeur trouvée vaut pour Orca si ses largeurs sont proches."))
        gcmd.respond_info("\n".join(lines))
        if do_print:
            self.gcode.run_script_from_command('SDCARD_PRINT_FILE FILENAME="%s"' % fname)

    # -- INDX_AUTO_PA_CHECK --------------------------------------------------
    cmd_INDX_AUTO_PA_CHECK_help = (
        T("Compare les réglages d'Orca d'un fichier (le fichier en impression, ou FILE= : "
        "un G-code, ou un profil filament Orca .json déposé dans la page) aux mesures "
        "du profil du filament. FILAMENT= STOP=1 (arrête l'impression si ça diffère) "
        "QUIET=1 (rien quand tout va)"))

    def _gcodes_dir(self):
        vsd = self.printer.lookup_object("virtual_sdcard", None)
        d = getattr(vsd, "sdcard_dirname", None) if vsd is not None else None
        return os.path.realpath(os.path.expanduser(d)) if d else None

    def _check_path(self, gcmd, raw):
        """FILE= -> an absolute path inside the G-code folder or the results
        folder (orca/<preset>.json), nothing else."""
        roots = [r for r in (self._gcodes_dir(), os.path.realpath(self.results_dir)) if r]
        rel = raw.strip().lstrip("/")
        for prefix in ("gcodes/", "config/indx_auto_pa/"):
            if rel.startswith(prefix):
                rel = rel[len(prefix):]
        for root in roots:
            path = os.path.realpath(os.path.join(root, rel))
            if path.startswith(root + os.sep) and os.path.isfile(path):
                return path
        raise gcmd.error(T("INDX_AUTO_PA_CHECK : fichier %s introuvable (dossier des G-code "
                         "ou %s/orca)") % (raw, os.path.basename(self.results_dir.rstrip("/"))))

    def cmd_INDX_AUTO_PA_CHECK(self, gcmd):
        raw = gcmd.get("FILE", "").strip()
        stop = gcmd.get_int("STOP", 0, minval=0, maxval=1)
        quiet = gcmd.get_int("QUIET", 0, minval=0, maxval=1)
        if raw:
            path = self._check_path(gcmd, raw)
        else:
            vsd = self.printer.lookup_object("virtual_sdcard", None)
            st = vsd.get_status(self.reactor.monotonic()) if vsd is not None else {}
            path = st.get("file_path")
            if not path or not os.path.isfile(path):
                raise gcmd.error(T("INDX_AUTO_PA_CHECK : pas de fichier en impression : donne FILE="))
        try:
            info = sl.read_settings(path)
        except (OSError, ValueError) as e:
            raise gcmd.error(T("INDX_AUTO_PA_CHECK : %s illisible (%s)") % (os.path.basename(path), e))
        name = os.path.basename(path)
        if not info["settings"]:
            msg = T("INDX_AUTO_PA_CHECK : %s : aucun réglage de slicer trouvé") % name
            self._last_check = {"file": name, "error": msg, "date": time.strftime("%Y-%m-%d %H:%M:%S")}
            gcmd.respond_info(msg)
            return
        # the filament on the head matters for a print, not for a preset
        loaded = self._loaded().get("material") if info["kind"] == "gcode" else None
        raw_fil = gcmd.get("FILAMENT", "").strip()
        if raw_fil:
            prof, why = self.profiles.get(raw_fil), T("FILAMENT=%s") % raw_fil
        else:
            prof, why = sl.profile_for(info["settings"], self.profiles, loaded)
        rows = sl.compare(info["settings"], prof, loaded=loaded) if prof else []
        if not prof and loaded and not sl.same_material(loaded, sl.value(info["settings"], "filament_type")):
            rows = sl.compare(info["settings"], {}, loaded=loaded)
        out = sl.summary(info, prof, why, rows)
        out.update({"file": name, "path": path, "date": time.strftime("%Y-%m-%d %H:%M:%S")})
        self._last_check = out
        lines = [T("INDX_AUTO_PA_CHECK %s : %s%s") % (
            name, T("profil filament Orca « %s »") % out["orca_profile"] if out["orca_profile"] else T("profil Orca inconnu"),
            " (%s)" % out["slicer"] if out["slicer"] else "")]
        if not prof:
            lines.append(T("  Pas de profil Auto PA pour ce filament (%s) : rien à comparer.")
                         % (out["filament_type"] or T("type inconnu")))
            for r in rows:
                lines.append(T("  À CHANGER %s : %s") % (r["label"], r["advice"]))
        else:
            lines.append(T("  Comparé au profil Auto PA %s (%s)") % (prof["name"], why))
            for r in rows:
                mark = {"ok": "ok", "low": "info", "diff": T("À CHANGER"), "high": T("À CHANGER"),
                        "range": "ATTENTION"}[r["state"]]
                lines.append(T("  %-9s %s : Orca %s%s, mesuré %s%s%s") % (
                    mark, r["label"], r["orca"], (" " + r["unit"]) if r["unit"] else "",
                    r["measured"], (" " + r["unit"]) if r["unit"] else "",
                    (T(" : ") + r["advice"]) if r["advice"] else ""))
            if not rows:
                lines.append(T("  Rien de mesuré à comparer dans ce profil."))
            elif out["differences"]:
                lines.append(T("  Le profil Orca corrigé : bouton Orca du profil %s dans la page "
                             "Auto PA.") % prof["name"])
        if quiet and not out["differences"]:
            return
        gcmd.respond_info("\n".join(lines))
        if stop and out["differences"]:
            raise gcmd.error(T("INDX_AUTO_PA_CHECK : le profil Orca de %s ne suit pas les mesures "
                             "(%d réglage%s), impression arrêtée (STOP=1)") % (
                                 name, out["differences"], "s" if out["differences"] > 1 else ""))

    def _profile_line(self, p):
        parts = [p["name"]]
        if p.get("material") and p["material"] != p["name"]:
            parts.append("(%s)" % p["material"])
        if p.get("nozzle"):
            parts.append(T("buse %.2g") % p["nozzle"])
        if p.get("temp"):
            parts.append("%.0f °C" % p["temp"])
        pa = p.get("pa") or {}
        if pa.get("k") is not None:
            parts.append("K %.4f%s" % (pa["k"], T(" à %.0f °C") % pa["temp"] if pa.get("temp") else ""))
        fl_ = p.get("flow") or {}
        if fl_.get("max_flow") is not None:
            parts.append(T("débit max %.1f mm³/s") % fl_["max_flow"])
        rr = p.get("retract") or {}
        if rr.get("length") is not None:
            parts.append(T("rétraction %.2f mm") % rr["length"])
        fr = p.get("flow_ratio") or {}
        if fr.get("value") is not None:
            parts.append("flow ratio %.3f" % fr["value"])
        tt = p.get("temps") or {}
        if tt.get("chosen") is not None:
            parts.append(T("(température testée : %.0f °C)") % tt["chosen"])
        br = p.get("brand") or {}
        if br.get("brand") or br.get("product"):
            rng = ""
            if br.get("temp_min") is not None and br.get("temp_max") is not None:
                rng = " %.0f-%.0f °C" % (br["temp_min"], br["temp_max"])
            parts.append("[%s%s]" % (" ".join(x for x in (br.get("brand"), br.get("product")) if x), rng))
        if p.get("note"):
            parts.append("— %s" % p["note"])
        return " ".join(parts)

    def _profiles_text(self):
        profs = self.profiles.status()
        if not profs:
            return (T("INDX_AUTO_PA : aucun profil. Une mesure avec FILAMENT= (ou le "
                    "filament chargé connu de l'INDX) en crée un."))
        lines = [T("INDX_AUTO_PA : %d profil%s") % (len(profs), "s" if len(profs) > 1 else "")]
        for key in sorted(profs):
            lines.append("  " + self._profile_line(profs[key]))
        return "\n".join(lines)

    # -- files ---------------------------------------------------------------
    def _save(self, res, meta, t_rel, force, plans, html, curves=None, rid=None):
        import numpy as np

        os.makedirs(self.results_dir, exist_ok=True)
        rid = rid or "%s_%dC_%s" % (_slug(meta["filament"]), round(meta["temp"] or 0),
                                    time.strftime("%Y%m%d-%H%M%S"))
        base = os.path.join(self.results_dir, rid)

        summary = dict(meta)
        summary.update({
            "id": rid, "kind": "pressure_advance", "curves": curves, "k_opt": res.k_opt, "k_opt_source": res.k_opt_source,
            "k_spread": res.k_spread, "estimates": res.estimates,
            "k_measured": res.k_measured, "exp_ci": res.exp_ci, "exp_n": res.exp_n,
            "force_sign": res.force_sign, "force_delta_g": res.force_delta,
            "noise_g": res.noise_std, "sample_rate_hz": res.sample_rate_hz,
            "notes": res.notes,
            "plans": [{"k": p.k, "t_start": p.t_start, "t_end": p.t_end,
                       "rising": p.rising, "falling": p.falling} for p in plans],
        })
        _atomic_write(base + ".json", json.dumps(_nonan(summary), indent=1, default=_json_default,
                                                 ensure_ascii=False))

        rows = ["k;n_samples;phase_lag_ms;integral_area;segments_ok;segments_total;"
                "bd_cost;fall_signed_area;rise_signed_area;k_estimate;overshoot;"
                "undershoot;rise_delay;fall_delay;settling_time"]
        for i, (pk, bk) in enumerate(zip(res.per_k, res.bd_per_k)):
            m = bk.medians
            cost = res.bd_cost[i] if i < len(res.bd_cost) else float("nan")
            rows.append(";".join(_fmt(v) for v in (
                pk.k, pk.n_samples, pk.phase_lag_ms, pk.integral_area,
                bk.n_segments_included, bk.n_segments_total, cost,
                m.get("fall_signed_area"), m.get("rise_signed_area"),
                m.get("k_estimate"), m.get("overshoot"), m.get("undershoot"),
                m.get("rise_delay"), m.get("fall_delay"), m.get("settling_time"))))
        _atomic_write(base + ".csv", "\n".join(rows) + "\n")
        _atomic_write(base + ".html", html)
        tmp = base + ".tmp.npz"
        np.savez_compressed(tmp, t=np.asarray(t_rel, dtype=np.float32),
                            force=np.asarray(force, dtype=np.float32))
        os.replace(tmp, base + ".npz")
        self._prune()
        return rid

    def _prune(self):
        try:
            names = os.listdir(self.results_dir)
        except OSError:
            return
        ids = sorted({n.rsplit(".", 1)[0] for n in names
                      if n.endswith(".json") and _RESULT_ID_RE.search(n[:-5])},
                     key=lambda n: n.rsplit("_", 1)[-1], reverse=True)
        for old in ids[self.keep_results:]:
            for ext in (".json", ".csv", ".html", ".npz"):
                try:
                    os.remove(os.path.join(self.results_dir, old + ext))
                except OSError:
                    pass


def _pct(v):
    return "%.0f" % v if v is not None and math.isfinite(v) else "-"


def _series_levels(res):
    """A flow result's levels for the series report; "used" is false from a
    heater cut on (the nozzle cooling, not the melt, sets those forces)."""
    cut = res.heater_flow if res.heater_cut else None
    lv = res.levels

    def c(v, nd):
        return round(v, nd) if v is not None and math.isfinite(v) else None
    return {
        "flow": [x.flow for x in lv],
        "force_mean": [c(x.force_mean, 1) for x in lv],
        "force_std": [c(x.force_std, 2) for x in lv],
        "fit": [c(float(res.fit.eval(x.flow)), 1) if res.fit is not None else None for x in lv],
        "temp_mean": [c(x.temp_mean, 2) for x in lv],
        "power_mean": [c(x.power_mean, 3) for x in lv],
        "model_gap": [c(x.gap_max, 1) for x in lv],
        "used": [cut is None or x.flow < cut - 1e-9 for x in lv],
    }


# the three temperatures proposed after INDX_FLOW_TEMPS (French; T() at use)
PROPOSAL_LABELS = {"flow": "Débit max", "balance": "Compromis", "quality": "Qualité"}
QUALITY_FRAC = 0.8


def propose_temps(rows, target=None):
    """Three ways to pick the temperature, the choice left to the user:
    flow, the highest max flow (the coolest on a tie); balance, the coolest
    within 10 % of the best flow; quality, the coolest that gives TARGET,
    else the coolest within 20 % of the best flow (cooler: sharper detail,
    less ooze and stringing; hotter: stronger layers, which this test does
    not see)."""
    ok = [r for r in rows if not r.get("error") and r.get("max_flow") is not None]
    if not ok:
        return []
    best = max(r["max_flow"] for r in ok)

    def item(key, r, why):
        if r is None:
            return {"key": key, "temp": None, "why": why}
        return {"key": key, "temp": r["temp"], "max_flow": r["max_flow"],
                "external": r.get("external"), "above_range": bool(r.get("above_range")),
                "limit": r.get("limit"), "result": r.get("result"), "why": why}

    top = max(ok, key=lambda r: (bool(r.get("above_range")), r["max_flow"], -r["temp"]))
    out = [item("flow", top, T("le plus haut débit mesuré"))]
    near = min((r for r in ok if r["max_flow"] >= 0.9 * best), key=lambda r: r["temp"])
    out.append(item("balance", near, T("la plus basse à moins de 10 %% du meilleur débit "
                                       "(%.1f mm³/s)") % best))
    if target:
        reach = [r for r in ok if r.get("above_range") or r["max_flow"] >= target]
        out.append(item("quality", min(reach, key=lambda r: r["temp"]) if reach else None,
                        T("la plus basse qui donne %.1f mm³/s") % target if reach
                        else T("aucune température n'atteint %.1f mm³/s") % target))
    else:
        low = min((r for r in ok if r["max_flow"] >= QUALITY_FRAC * best), key=lambda r: r["temp"])
        out.append(item("quality", low, T("la plus basse à moins de %.0f %% du meilleur débit")
                        % (100 * (1 - QUALITY_FRAC))))
    return out


def spread_spots(n, spacing, centre, xr, yr):
    """n offsets (dx, dy) from the park position for INDX_FLOW_TEMPS, on a
    grid of step spacing, nearest first, along X before Y, never the park
    position itself (the next measurement goes there) and inside xr, yr
    (absolute limits). Fewer points fit: the last ones are None (park)."""
    cx, cy = centre
    k = 1
    out = []
    while k <= 20 and len(out) < n:
        pts = []
        for i in range(-k, k + 1):
            for j in range(-k, k + 1):
                if (i, j) == (0, 0):
                    continue
                x, y = cx + i * spacing, cy + j * spacing
                if xr[0] <= x <= xr[1] and yr[0] <= y <= yr[1]:
                    pts.append((i, j))
        pts.sort(key=lambda p: (p[0] ** 2 + p[1] ** 2, abs(p[1]), abs(p[0]), -p[0], -p[1]))
        out = [(i * spacing, j * spacing) for i, j in pts]
        if len(pts) >= n or k * spacing > max(xr[1] - xr[0], yr[1] - yr[0]):
            break
        k += 1
    return (out + [None] * n)[:n]


def _mark_stop(row):
    """A sweep stopped by the heater check (cut, target at 0, nozzle far
    below): the heater failed during its last level, so that level goes out
    of the series curves, like the levels from a detected cut."""
    lv = row.get("levels") or {}
    if not row.get("stopped") or row.get("cut_flow") is not None or not lv.get("flow"):
        return row
    lv["used"][-1] = False
    row["cut_flow"] = lv["flow"][-1]
    return row


def choose_temp(rows, target=None):
    """The temperature to keep from INDX_FLOW_TEMPS rows: with TARGET, the
    lowest one that reaches it; else the lowest one within 10 % of the best
    flow (past it, more heat buys little flow and costs detail and ooze)."""
    ok = [r for r in rows if not r.get("error") and r.get("max_flow") is not None]
    if not ok:
        return None, ""
    if target:
        reach = [r for r in ok if r["above_range"] or r["max_flow"] >= target]
        if reach:
            r = min(reach, key=lambda r: r["temp"])
            return r, T("la plus basse qui donne %.1f mm³/s") % target
        r = max(ok, key=lambda r: r["max_flow"])
        return r, (T("aucune n'atteint %.1f mm³/s : la plus haute en débit (%.1f)")
                   % (target, r["max_flow"]))
    best = max(r["max_flow"] for r in ok)
    near = [r for r in ok if r["max_flow"] >= 0.9 * best]
    r = min(near, key=lambda r: r["temp"])
    return r, (T("la plus basse à moins de 10 %% du meilleur débit (%.1f mm³/s)") % best)


class _Params:
    """A gcode command with some parameters replaced (INDX_FLOW_TEMPS runs
    INDX_MAX_FLOW once per temperature with its own TEMP=)."""

    def __init__(self, gcmd, over):
        self._g = gcmd
        self._o = {k.upper(): v for k, v in over.items()}
        self.error = gcmd.error

    def get(self, name, *args, **kw):
        if name in self._o:
            return str(self._o[name])
        return self._g.get(name, *args, **kw)

    def get_float(self, name, *args, **kw):
        if name in self._o:
            return float(self._o[name])
        return self._g.get_float(name, *args, **kw)

    def get_int(self, name, *args, **kw):
        if name in self._o:
            return int(self._o[name])
        return self._g.get_int(name, *args, **kw)

    def respond_info(self, *args, **kw):
        return self._g.respond_info(*args, **kw)

    def __getattr__(self, name):
        return getattr(self._g, name)


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, int):
        return str(v)
    try:
        v = float(v)
    except (TypeError, ValueError):
        return str(v)
    return "" if v != v else ("%.6g" % v)


def _nonan(o):
    """NaN and inf as null: the browser's JSON.parse refuses them."""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: _nonan(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_nonan(v) for v in o]
    return o


def _json_default(o):
    try:
        return float(o)
    except (TypeError, ValueError):
        return str(o)


def _atomic_write(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def load_config(config):
    return IndxAutoPA(config)
