# INDX heatsink fan speed - cap the speed of the INDX tool heatsink fan
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# Kalico's INDX module (klippy/extras/indx/heatsink_fan.py) drives the
# heatsink fan of the Smart Head itself: full speed (1.0, fixed in its code,
# no config option) whenever a toolboard heater has a target, the nozzle is
# at 40 C or more, or a stepper of the toolboard (the extruder) is enabled.
# This plugin caps that speed, and can move the 40 C threshold, without
# changing Kalico:
#
#   [indx_heatsink_speed]
#   speed: 0.7
#   on_temp: 40
#
# and, to try values without restarting:
#   SET_INDX_HEATSINK_SPEED SPEED=0.6 ON_TEMP=45
#
# on_temp: with it set, the plugin runs Kalico's on/off check itself (the
# same rules, with this threshold in place of 40 C): the fan still runs
# whenever a toolboard heater has a target or a toolboard stepper is
# enabled, and the blocked fan check stays.
#
# Kept as Kalico has it:
#   - when it turns on and off (Kalico's rules above);
#   - full speed if Klipper shuts down (shutdown_speed 1.0, set on the MCU);
#   - Kalico's blocked fan check: below 1000 rpm for 5 s while on, Klipper
#     shuts down ("INDX Heatsink fan block detected"). So the speed has a
#     floor (min_speed, 0.4 by default).
# Less airflow on the heatsink risks heat creep (clogs, mostly PLA in a warm
# enclosure). Lower it step by step and test long prints.
#
# Board guard: the same fan cools the Smart Head's board. Kalico shuts down
# when that board passes 100 C ("temperature_sensor <toolboard>_board ... not
# in range"), which a capped fan in a hot enclosure (ABS, bed at 110 C) can
# reach. At board_temp (70 C by default) the plugin lifts the cap and runs the
# fan at full speed, even when Kalico has it off (the head idle in a hot
# enclosure), until the board is back under board_temp - 5 C. board_temp: 0
# turns the guard off.
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
import logging
import os


def _i18n():
    """The shared language module (indx_i18n.py, next to this file's real path)."""
    import importlib.util
    import sys
    mod = sys.modules.get("indx_auto_pa_i18n")
    if mod is None:
        path = os.path.join(os.path.dirname(os.path.realpath(__file__)), "indx_i18n.py")
        spec = importlib.util.spec_from_file_location("indx_auto_pa_i18n", path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["indx_auto_pa_i18n"] = mod
        spec.loader.exec_module(mod)
    return mod


I18N = _i18n()
T = I18N.T

KALICO_CLASS = "IndxHeatsinkFan"
KALICO_ON_TEMP = 40.0
BOARD_TEMP = 70.0               # guard: full speed from here (Kalico shuts down at 100 C)
BOARD_HYST = 5.0
BOARD_CHECK = 2.0
BLOCKED_CHECK_SECONDS = 5      # as Kalico's heatsink_fan.py
BLOCKED_RPM = 1000.0
# what the on/off check of Kalico's IndxHeatsinkFan uses
NEEDED = ("heaters", "steppers", "is_active", "active_stopped_count", "fan", "toolboard")


class IndxHeatsinkSpeed:
    def __init__(self, config):
        self.printer = config.get_printer()
        I18N.setup(self.printer)
        self.min_speed = config.getfloat("min_speed", 0.4, minval=0.2, maxval=1.0)
        self.speed = config.getfloat("speed", 1.0, minval=self.min_speed, maxval=1.0)
        self.on_temp = config.getfloat("on_temp", None, minval=25.0, maxval=60.0)
        self.board_temp = config.getfloat("board_temp", BOARD_TEMP, minval=0.0, maxval=95.0)
        if 0.0 < self.board_temp < 40.0:
            raise config.error("indx_heatsink_speed: board_temp 40..95 C, or 0 to turn the guard off")
        self.fans = []
        self.boards = {}            # fan name -> board sensor object
        self.boosted = {}           # fan name -> board temperature when boosted
        self.reactor = self.printer.get_reactor()
        self.printer.register_event_handler("klippy:connect", self._handle_connect)
        gcode = self.printer.lookup_object("gcode")
        gcode.register_command("SET_INDX_HEATSINK_SPEED", self.cmd_SET_INDX_HEATSINK_SPEED,
                               desc=T(self.cmd_SET_INDX_HEATSINK_SPEED_help))

    def _handle_connect(self):
        # Kalico's INDX module registers its fan as "heater_fan <toolboard>_heatsink"
        for name, obj in self.printer.lookup_objects("heater_fan"):
            if type(obj).__name__ != KALICO_CLASS or not hasattr(obj, "fan"):
                continue
            self._wrap(obj, name)
            if self.on_temp is not None:
                self._own_check(name, obj)
            self.fans.append((name, obj))
            # "heater_fan indx_heatsink" -> "temperature_sensor indx_board"
            tb = name.split(" ", 1)[-1]
            if tb.endswith("_heatsink"):
                board = self.printer.lookup_object(
                    "temperature_sensor %s_board" % tb[:-len("_heatsink")], None)
                if board is not None:
                    self.boards[name] = board
        if not self.fans:
            raise self.printer.config_error(
                "indx_heatsink_speed: no INDX heatsink fan found (needs Kalico's "
                "INDX module, the [indx] section)")
        logging.info("indx_heatsink_speed: %s capped at %.0f%%, on at %s C, board guard %s",
                     ", ".join(n for n, _ in self.fans), 100.0 * self.speed,
                     self.on_temp if self.on_temp is not None else KALICO_ON_TEMP,
                     ("at %.0f C" % self.board_temp) if self.board_temp and self.boards
                     else "off")
        if self.board_temp and self.boards:
            self.reactor.register_timer(self._board_check, self.reactor.monotonic() + BOARD_CHECK)

    def _cap(self, name):
        return 1.0 if name in self.boosted else self.speed

    def _wrap(self, hs, name=None):
        fan = hs.fan
        orig = fan.set_speed
        owner = self

        def set_speed(value, print_time=None):
            # Kalico asks for 1.0 when the fan turns on and 0.0 when it turns off
            if value > 0.0:
                value = min(value, owner._cap(name))
            elif name in owner.boosted:
                value = 1.0         # the board is hot: no off while boosted
            return orig(value, print_time)

        fan.set_speed = set_speed

    def _board_check(self, eventtime):
        if not self.board_temp:
            return self.reactor.NEVER
        for name, hs in self.fans:
            board = self.boards.get(name)
            if board is None:
                continue
            try:
                t = float(board.get_status(eventtime)["temperature"])
            except Exception:
                continue
            if name not in self.boosted and t >= self.board_temp:
                self.boosted[name] = t
                hs.fan.set_speed(1.0)
                self._respond(T("INDX : carte de la tête à %.0f °C : ventilateur du radiateur "
                              "à 100 %% jusqu'à %.0f °C (board_temp de [indx_heatsink_speed]). "
                              "Kalico s'arrête à 100 °C.") % (t, self.board_temp - BOARD_HYST))
            elif name in self.boosted and t < self.board_temp - BOARD_HYST:
                del self.boosted[name]
                hs.fan.set_speed(1.0 if getattr(hs, "is_active", False) else 0.0)
                logging.info("indx_heatsink_speed: board back at %.1f C, cap %.0f%%",
                             t, 100.0 * self.speed)
        return eventtime + BOARD_CHECK

    def _respond(self, msg):
        logging.warning("indx_heatsink_speed: %s", msg)
        try:
            self.printer.lookup_object("gcode").respond_raw("!! " + msg)
        except Exception:
            pass

    def _own_check(self, name, hs):
        """Kalico registers hs.check_event as a timer at klippy:ready; this
        runs at klippy:connect, so the timer gets this copy of it, with
        on_temp in place of 40 C."""
        missing = [a for a in NEEDED if not hasattr(hs, a)]
        if missing or not callable(getattr(hs, "check_event", None)):
            raise self.printer.config_error(
                "indx_heatsink_speed: on_temp needs Kalico's INDX heatsink fan "
                "as this plugin knows it (missing: %s). Remove on_temp, or "
                "update INDX_auto_PA." % ", ".join(missing or ["check_event"]))
        owner = self

        def check_event(eventtime):
            activate = False
            for heater in hs.heaters:
                current_temp, target_temp = heater.get_temp(eventtime)
                activate |= bool(target_temp != 0.0)
                activate |= current_temp >= owner.on_temp
            for s in hs.steppers:
                activate |= s.is_motor_enabled()
            rpm = hs.fan.get_status(eventtime)["rpm"] or 0.0
            if hs.is_active and activate:
                if rpm < BLOCKED_RPM:
                    hs.active_stopped_count += 1
                    if hs.active_stopped_count >= BLOCKED_CHECK_SECONDS:
                        hs.toolboard.printer.invoke_shutdown(
                            "INDX Heatsink fan block detected")
                        return hs.toolboard.printer.get_reactor().NEVER
            else:
                hs.active_stopped_count = 0
            if not hs.is_active and activate:
                hs.is_active = True
                hs.fan.set_speed(1.0)
            elif hs.is_active and not activate:
                hs.is_active = False
                hs.fan.set_speed(0.0)
            return eventtime + 1.0

        hs.check_event = check_event

    cmd_SET_INDX_HEATSINK_SPEED_help = (
        "INDX heatsink fan until the next restart: SPEED=0.4..1.0 caps its "
        "speed, ON_TEMP=25..60 its threshold (with on_temp: in the config). "
        "Put them in [indx_heatsink_speed] to keep them")

    def cmd_SET_INDX_HEATSINK_SPEED(self, gcmd):
        speed = gcmd.get_float("SPEED", None, minval=self.min_speed, maxval=1.0)
        on_temp = gcmd.get_float("ON_TEMP", None, minval=25.0, maxval=60.0)
        if on_temp is not None:
            if self.on_temp is None:
                raise gcmd.error(
                    "ON_TEMP needs on_temp: in [indx_heatsink_speed] (then RESTART): "
                    "without it, Kalico's own check runs, with 40 C")
            self.on_temp = on_temp
        if speed is not None:
            self.speed = speed
            for name, hs in self.fans:
                if getattr(hs, "is_active", False) and name not in self.boosted:
                    hs.fan.set_speed_from_command(self.speed)
        now = self.printer.get_reactor().monotonic()
        lines = []
        for name, hs in self.fans:
            st = hs.get_status(now)
            board = self.boards.get(name)
            bt = None
            if board is not None:
                try:
                    bt = float(board.get_status(now)["temperature"])
                except Exception:
                    bt = None
            lines.append(T("%s : plafond %.0f %%, démarre à %.0f °C, %s, %.0f tr/min%s%s") % (
                name, 100.0 * self.speed,
                self.on_temp if self.on_temp is not None else KALICO_ON_TEMP,
                "en marche" if getattr(hs, "is_active", False) or name in self.boosted
                else T("arrêté"),
                st.get("rpm") or 0.0,
                (T(", carte à %.0f °C") % bt) if bt is not None else "",
                (T(", PLEIN RÉGIME (carte chaude)") if name in self.boosted else
                 (T(", 100 %% dès %.0f °C de carte") % self.board_temp) if self.board_temp and board
                 is not None else "")))
        if speed is not None or on_temp is not None:
            lines.append(T("Jusqu'au prochain redémarrage. Pour le garder, dans "
                         "[indx_heatsink_speed] : speed: %.2f%s") % (
                             self.speed, ", on_temp: %.0f" % self.on_temp
                             if self.on_temp is not None else ""))
        gcmd.respond_info("\n".join(lines))

    def get_status(self, eventtime):
        return {"speed": self.speed, "min_speed": self.min_speed,
                "on_temp": self.on_temp if self.on_temp is not None else KALICO_ON_TEMP,
                "board_temp": self.board_temp, "boosted": sorted(self.boosted),
                "fans": [n for n, _ in self.fans]}


def load_config(config):
    return IndxHeatsinkSpeed(config)
