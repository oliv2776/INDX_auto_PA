# INDX chamber soak - wait for the enclosure air, not for a time
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# ABS, ASA, PC and PA bond between layers when the air around the part is
# warm (45-55 C). A fixed soak time is too short on a cold day and too long
# on a warm one: this command waits for a chamber thermometer to reach the
# temperature of the material, and stops waiting when the chamber stops
# warming (its ceiling with this bed and room) or after a time limit.
#
#   [indx_chamber_soak]
#   sensor: temperature_sensor chamber
#   #targets: ABS:45, ASA:45, PC:50, PA:45, HIPS:45
#   #timeout: 30          minutes; 0: no limit
#   #on_timeout: continue  or stop (the print start stops with an error)
#   #plateau: 0.3          C gained over plateau_time below which the
#   #plateau_time: 5       chamber is taken as warm as it gets (minutes)
#   #fan: 0                part fan % while waiting (stirs the air)
#
#   INDX_CHAMBER_SOAK [MATERIAL=] [TARGET=] [TIMEOUT=] [FAN=]
#
# Without MATERIAL=, the material INDX records for the tool on the head
# (t<n>_material). A material without a target (PLA, PETG...) waits for
# nothing. In INDX Suite's print start, after the bed soak and before G28:
#   INDX_PRINT_SETUP BEFORE_HOME=INDX_CHAMBER_SOAK
#
# Skipping a running wait: a typed command waits for the print start to
# finish, so the wait watches for a file instead, written by the Skip
# button of the Auto PA page (config/indx_auto_pa/chamber_skip). Cancelling
# the print also ends it.
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
import logging
import os
import re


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

DEFAULT_TARGETS = "ABS:45, ASA:45, PC:50, PA:45, HIPS:45"
SKIP_FILE = "chamber_skip"


def parse_targets(text):
    """'ABS:45, ASA:45' -> {'ABS': 45.0, 'ASA': 45.0}"""
    out = {}
    for part in re.split(r"[,\n]", text or ""):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^([A-Za-z0-9_+.\-]+)\s*[:=]\s*([0-9.]+)$", part)
        if not m:
            raise ValueError("cible invalide '%s' (forme MATERIAU:temp)" % part)
        t = float(m.group(2))
        if not 0.0 <= t <= 90.0:
            raise ValueError(T("cible %s hors de 0-90 C") % part)
        out[m.group(1).upper()] = t
    return out


def target_for(material, targets):
    """Exact name first, else the longest target name the material starts
    with (ABS_CF -> ABS). None: no wait for this material."""
    m = (material or "").strip().upper()
    if not m:
        return None, None
    if m in targets:
        return m, targets[m]
    best = None
    for k in targets:
        if m.startswith(k) and (best is None or len(k) > len(best)):
            best = k
    return (best, targets[best]) if best else (None, None)


class SoakTracker:
    """Decides, from (seconds, temperature) samples, when the wait ends.
    Pure: no Klipper. end is None while waiting, else 'reached', 'plateau',
    'timeout'."""

    def __init__(self, target, timeout_s=0.0, plateau=0.3, plateau_s=300.0):
        self.target = target
        self.timeout_s = timeout_s
        self.plateau = plateau
        self.plateau_s = plateau_s
        self.samples = []
        self.end = None

    def add(self, t, temp):
        self.samples.append((t, temp))
        # keep what the rate and the plateau need
        keep = max(self.plateau_s, 180.0) + 5.0
        while self.samples and self.samples[0][0] < t - keep:
            self.samples.pop(0)
        if temp >= self.target:
            self.end = "reached"
        elif self.timeout_s and t >= self.timeout_s:
            self.end = "timeout"
        elif self.plateau_s and t >= self.plateau_s:
            old = [s for s in self.samples if s[0] <= t - self.plateau_s + 1.0]
            if old and temp - old[-1][1] < self.plateau:
                self.end = "plateau"
        return self.end

    def rate(self):
        """C per minute over the last 3 minutes (least squares), or None."""
        if len(self.samples) < 2:
            return None
        t_end = self.samples[-1][0]
        pts = [s for s in self.samples if s[0] >= t_end - 180.0]
        if len(pts) < 2 or pts[-1][0] - pts[0][0] < 30.0:
            return None
        n = len(pts)
        mt = sum(p[0] for p in pts) / n
        my = sum(p[1] for p in pts) / n
        sxx = sum((p[0] - mt) ** 2 for p in pts)
        if sxx <= 0:
            return None
        sxy = sum((p[0] - mt) * (p[1] - my) for p in pts)
        return 60.0 * sxy / sxx

    def eta_min(self):
        r = self.rate()
        if r is None or r < 0.05 or not self.samples:
            return None
        return max(0.0, (self.target - self.samples[-1][1]) / r)


class IndxChamberSoak:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.name = config.get_name()
        self.sensor_name = config.get("sensor")
        try:
            self.targets = parse_targets(config.get("targets", DEFAULT_TARGETS))
        except ValueError as e:
            raise config.error("[%s] targets: %s" % (self.name, e))
        self.timeout = config.getfloat("timeout", 30.0, minval=0.0, maxval=240.0)
        self.on_timeout = config.get("on_timeout", "continue").strip().lower()
        if self.on_timeout not in ("continue", "stop"):
            raise config.error(T("[%s] on_timeout: continue ou stop") % self.name)
        self.plateau = config.getfloat("plateau", 0.3, minval=0.0, maxval=5.0)
        self.plateau_time = config.getfloat("plateau_time", 5.0, minval=0.0, maxval=60.0)
        self.fan = config.getfloat("fan", 0.0, minval=0.0, maxval=100.0)
        config_file = self.printer.get_start_args().get("config_file", "")
        config_dir = os.path.dirname(os.path.expanduser(config_file)) or "."
        self.skip_path = os.path.join(config_dir, "indx_auto_pa", SKIP_FILE)
        self.sensor = None
        self.state = {"active": False}
        self.last = None
        self.printer.register_event_handler("klippy:connect", self._connect)
        I18N.setup(self.printer)
        gcode = self.printer.lookup_object("gcode")
        gcode.register_command("INDX_CHAMBER_SOAK", self.cmd_SOAK,
                               desc=T("Attend que l'enceinte atteigne la température du matériau"))

    def _connect(self):
        self.sensor = self.printer.lookup_object(self.sensor_name, None)
        if self.sensor is None:
            logging.warning("indx_chamber_soak: no [%s] for the chamber", self.sensor_name)

    def _chamber(self, eventtime):
        if self.sensor is None:
            return None
        try:
            if hasattr(self.sensor, "get_temp"):
                return float(self.sensor.get_temp(eventtime)[0])
            return float(self.sensor.get_status(eventtime)["temperature"])
        except Exception:
            logging.exception("indx_chamber_soak: chamber sensor unreadable")
            return None

    def _loaded_material(self, eventtime):
        ap = self.printer.lookup_object("indx_auto_pa", None)
        if ap is not None:
            try:
                return (ap.get_status(eventtime).get("loaded") or {}).get("material")
            except Exception:
                logging.exception("indx_chamber_soak: no loaded material from indx_auto_pa")
        return None

    def _bed_target(self, eventtime):
        bed = self.printer.lookup_object("heater_bed", None)
        if bed is None:
            return None
        try:
            return float(bed.get_status(eventtime).get("target", 0.0))
        except Exception:
            return None

    def _cancelled(self):
        sd = self.printer.lookup_object("virtual_sdcard", None)
        return bool(sd is not None and getattr(sd, "must_pause_work", False))

    def _clear_skip(self):
        try:
            os.remove(self.skip_path)
        except OSError:
            pass

    def cmd_SOAK(self, gcmd):
        reactor = self.printer.get_reactor()
        gcode = self.printer.lookup_object("gcode")
        now = reactor.monotonic()
        material = gcmd.get("MATERIAL", None) or self._loaded_material(now)
        key, target = target_for(material, self.targets)
        if gcmd.get("TARGET", None) is not None:
            target = gcmd.get_float("TARGET", minval=0.0, maxval=90.0)
        timeout = gcmd.get_float("TIMEOUT", self.timeout, minval=0.0, maxval=240.0)
        fan = gcmd.get_float("FAN", self.fan, minval=0.0, maxval=100.0)
        if not target:
            gcmd.respond_info(T("INDX > Enceinte : pas d'attente pour %s")
                              % (material or T("un filament inconnu")))
            return
        temp = self._chamber(now)
        if temp is None:
            raise gcmd.error(T("INDX_CHAMBER_SOAK : capteur [%s] introuvable ou illisible")
                             % self.sensor_name)
        if temp >= target:
            gcmd.respond_info(T("INDX > Enceinte à %.1f °C, %s demande %.0f °C : pas d'attente")
                              % (temp, material or key, target))
            self.last = {"material": material, "target": target, "start": temp, "end": temp,
                         "minutes": 0.0, "result": "reached"}
            return
        bed = self._bed_target(now)
        if bed is not None and bed <= 0:
            gcmd.respond_info(T("INDX > Attention : plateau éteint, l'enceinte ne chauffera pas "
                              "(chauffe le plateau avant INDX_CHAMBER_SOAK)"))
        gcmd.respond_info(
            T("INDX > Enceinte à %.1f °C : attente de %.0f °C pour %s (limite %s, arrêt si elle "
            "gagne moins de %.1f °C en %.0f min). Passer : bouton dans la page Auto PA.")
            % (temp, target, material or key, "%.0f min" % timeout if timeout else T("aucune"),
               self.plateau, self.plateau_time))
        tr = SoakTracker(target, timeout * 60.0, self.plateau, self.plateau_time * 60.0)
        self._clear_skip()
        if fan > 0:
            gcode.run_script_from_command("M106 S%d" % round(255 * fan / 100.0))
        toolhead = self.printer.lookup_object("toolhead", None)
        start = now
        next_report = now + 60.0
        end = None
        try:
            eventtime = now
            while True:
                if self.printer.is_shutdown():
                    raise gcmd.error(T("INDX_CHAMBER_SOAK : arrêt de Klipper"))
                if self._cancelled():
                    end = "cancelled"
                    break
                if os.path.exists(self.skip_path):
                    end = "skipped"
                    break
                temp = self._chamber(eventtime)
                if temp is None:
                    raise gcmd.error(T("INDX_CHAMBER_SOAK : capteur d'enceinte illisible"))
                end = tr.add(eventtime - start, temp)
                eta = tr.eta_min()
                rate = tr.rate()
                self.state = {"active": True, "material": material, "target": target,
                              "temperature": round(temp, 1),
                              "rate": None if rate is None else round(rate, 2),
                              "eta_min": None if eta is None else round(eta, 1),
                              "elapsed_min": round((eventtime - start) / 60.0, 1),
                              "timeout_min": timeout}
                if end:
                    break
                if eventtime >= next_report:
                    next_report = eventtime + 60.0
                    gcmd.respond_info(
                        T("INDX > Enceinte %.1f / %.0f °C%s%s") % (
                            temp, target,
                            ", %+.1f °C/min" % rate if rate is not None else "",
                            ", encore ~%.0f min" % eta if eta is not None else ""))
                if toolhead is not None:
                    toolhead.get_last_move_time()
                eventtime = reactor.pause(eventtime + 1.0)
        finally:
            self._clear_skip()
            if fan > 0:
                gcode.run_script_from_command("M107")
            minutes = (reactor.monotonic() - start) / 60.0
            self.last = {"material": material, "target": target,
                         "start": tr.samples[0][1] if tr.samples else None,
                         "end": tr.samples[-1][1] if tr.samples else None,
                         "minutes": round(minutes, 1), "result": end or "error"}
            self.state = {"active": False}
        t_end = self.last["end"]
        msg = {
            "reached": T("Enceinte à %.1f °C après %.0f min : on y va") % (t_end, minutes),
            "plateau": T("L'enceinte ne monte plus (%.1f °C après %.0f min, cible %.0f °C) : "
                       "on y va. Plus chaud : portes fermées, ventilation coupée, plateau "
                       "plus chaud ou un chauffage d'enceinte") % (t_end or 0.0, minutes, target),
            "timeout": T("Limite de %.0f min atteinte, enceinte à %.1f °C (cible %.0f °C)")
                       % (timeout, t_end or 0.0, target),
            "skipped": T("Attente passée à %.1f °C après %.0f min") % (t_end or 0.0, minutes),
            "cancelled": T("Attente arrêtée : impression annulée"),
        }[end]
        if end == "timeout" and self.on_timeout == "stop":
            raise gcmd.error(T("INDX_CHAMBER_SOAK : ") + msg)
        gcmd.respond_info("INDX > " + msg)
        if end == "cancelled":
            raise gcmd.error(T("INDX_CHAMBER_SOAK : impression annulée"))

    def get_status(self, eventtime):
        st = dict(self.state)
        st["sensor"] = self.sensor_name
        st["temperature_now"] = self._chamber(eventtime)
        st["targets"] = dict(self.targets)
        st["last"] = self.last
        return st


def load_config(config):
    return IndxChamberSoak(config)
