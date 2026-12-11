# INDX heatsink fan speed - cap the speed of the INDX tool heatsink fan
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# Kalico's INDX module (klippy/extras/indx/heatsink_fan.py) drives the
# heatsink fan of the Smart Head itself: full speed (1.0, fixed in its code,
# no config option) whenever a toolboard heater has a target, the nozzle is
# at 40 C or more, or a stepper of the toolboard (the extruder) is enabled.
# This plugin caps that speed, without changing Kalico:
#
#   [indx_heatsink_speed]
#   speed: 0.7
#
# and, to try a speed without restarting:
#   SET_INDX_HEATSINK_SPEED SPEED=0.6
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
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
import logging

KALICO_CLASS = "IndxHeatsinkFan"


class IndxHeatsinkSpeed:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.min_speed = config.getfloat("min_speed", 0.4, minval=0.2, maxval=1.0)
        self.speed = config.getfloat("speed", 1.0, minval=self.min_speed, maxval=1.0)
        self.fans = []
        self.printer.register_event_handler("klippy:connect", self._handle_connect)
        gcode = self.printer.lookup_object("gcode")
        gcode.register_command("SET_INDX_HEATSINK_SPEED", self.cmd_SET_INDX_HEATSINK_SPEED,
                               desc=self.cmd_SET_INDX_HEATSINK_SPEED_help)

    def _handle_connect(self):
        # Kalico's INDX module registers its fan as "heater_fan <toolboard>_heatsink"
        for name, obj in self.printer.lookup_objects("heater_fan"):
            if type(obj).__name__ != KALICO_CLASS or not hasattr(obj, "fan"):
                continue
            self._wrap(obj)
            self.fans.append((name, obj))
        if not self.fans:
            raise self.printer.config_error(
                "indx_heatsink_speed: no INDX heatsink fan found (needs Kalico's "
                "INDX module, the [indx] section)")
        logging.info("indx_heatsink_speed: %s capped at %.0f%%",
                     ", ".join(n for n, _ in self.fans), 100.0 * self.speed)

    def _wrap(self, hs):
        fan = hs.fan
        orig = fan.set_speed
        owner = self

        def set_speed(value, print_time=None):
            # Kalico asks for 1.0 when the fan turns on and 0.0 when it turns off
            if value > 0.0:
                value = min(value, owner.speed)
            return orig(value, print_time)

        fan.set_speed = set_speed

    cmd_SET_INDX_HEATSINK_SPEED_help = (
        "Cap the INDX heatsink fan speed until the next restart (SPEED=0.4..1.0). "
        "Put it in [indx_heatsink_speed] speed: to keep it")

    def cmd_SET_INDX_HEATSINK_SPEED(self, gcmd):
        speed = gcmd.get_float("SPEED", None, minval=self.min_speed, maxval=1.0)
        if speed is not None:
            self.speed = speed
            for _, hs in self.fans:
                if getattr(hs, "is_active", False):
                    hs.fan.set_speed_from_command(self.speed)
        now = self.printer.get_reactor().monotonic()
        lines = []
        for name, hs in self.fans:
            st = hs.get_status(now)
            lines.append("%s : plafond %.0f %%, %s, %.0f tr/min" % (
                name, 100.0 * self.speed,
                "en marche" if getattr(hs, "is_active", False) else "arrêté",
                st.get("rpm") or 0.0))
        if speed is not None:
            lines.append("Jusqu'au prochain redémarrage. Pour le garder : "
                         "[indx_heatsink_speed] speed: %.2f" % self.speed)
        gcmd.respond_info("\n".join(lines))

    def get_status(self, eventtime):
        return {"speed": self.speed, "min_speed": self.min_speed,
                "fans": [n for n, _ in self.fans]}


def load_config(config):
    return IndxHeatsinkSpeed(config)
