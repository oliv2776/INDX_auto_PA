# INDX eddy check - see why PROBE_EDDY_CURRENT_CALIBRATE refuses
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# Kalico's PROBE_EDDY_CURRENT_CALIBRATE reads the scanner every 0.04 mm from
# 0 to 4 mm above the accepted height and stops with "Failed calibration -
# frequency not increasing each step" without saying where. This command
# makes the same moves and readings (same steps, same timing), from a height
# you choose and with nothing to accept, and says at which heights the
# frequency does not increase, and why it likely does not.
#
#   [indx_eddy_check]
#
#   INDX_EDDY_CHECK CHIP=scanner [X=175] [Y=175] [START=0.3] [SPEED=5]
#   INDX_EDDY_CHECK CHIP=scanner SAVE=1 [START=0.2] [RETRIES=3]
#
# SAVE=1 calibrates the scanner from these readings, in place of
# PROBE_EDDY_CURRENT_CALIBRATE: a step that a passing disturbance spoiled is
# read again (with the step above it, RETRIES times at most), and once every
# step increases the table is applied and set for SAVE_CONFIG, in Kalico's
# format. Its heights are above Z0 from G28 (the load cell), so put the
# scanner over the G28 Z probe point with X= Y=.
#
# X, Y: where the scanner is read (the head moves so that the scanner, not
# the nozzle, is over that point, as the calibration does). START: the
# nozzle height of the lowest step, above Z0 (from G28): keep it above 0 so
# the nozzle, which is beside the scanner, cannot touch the bed.
# Every step goes to a CSV next to the Auto PA results
# (config/indx_auto_pa/eddy_check_<date>.csv).
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
import logging
import math
import os
import time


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

MAX_Z = 4.0          # as Kalico's EddyCalibration.do_calibration_moves
SAMP_DIST = 0.040


def analyse(steps):
    """steps: list of (z, [freqs]) in any order. Returns a dict for report()."""
    rows = []
    for z, freqs in sorted(steps):
        n = len(freqs)
        avg = sum(freqs) / n if n else float("nan")
        std = (math.sqrt(sum((f - avg) ** 2 for f in freqs) / n) if n else float("nan"))
        rows.append({"z": z, "n": n, "freq": avg, "std": std})
    # Kalico checks from the top down: each lower step must read higher
    bad = []
    last = 0.0
    for i in range(len(rows) - 1, -1, -1):
        r = rows[i]
        if not r["n"]:
            continue
        if r["freq"] <= last:
            bad.append(r)
        last = r["freq"]
    for i, r in enumerate(rows):
        r["delta"] = (r["freq"] - rows[i - 1]["freq"]) if i else float("nan")
    stds = sorted(r["std"] for r in rows if r["n"] > 1)
    noise = stds[len(stds) // 2] if stds else float("nan")
    missing = [r["z"] for r in rows if not r["n"]]
    return {"rows": rows, "bad": sorted(bad, key=lambda r: r["z"]), "noise": noise,
            "missing": missing}


def verdict(res, start):
    rows, bad = res["rows"], res["bad"]
    if res["missing"]:
        return (T("%d hauteurs sans mesure : le scanner a cessé d'envoyer des données "
                "(câble, connecteur) : Kalico refuse alors avec « incomplete sensor data ».")
                % len(res["missing"]))
    if not bad:
        return (T("La fréquence augmente à chaque pas de %.2f à %.2f mm : le scanner répond "
                "bien ici. Si la calibration échoue quand même, c'est la hauteur acceptée : "
                "la buse touche le plateau sur ses premiers pas. Accepte plus haut (avec un "
                "papier épais), le zéro de Z vient de la cellule de charge de toute façon.")
                % (rows[0]["z"], rows[-1]["z"]))
    zs = [r["z"] for r in bad]
    lo = rows[0]["z"]
    low_part = [z for z in zs if z < lo + 0.5]
    high_part = [z for z in zs if z > lo + 1.5]
    if len(low_part) == len(zs):
        return (T("Les pas en défaut sont tous en bas (%.2f à %.2f mm) : la buse touche ou "
                "frotte le plateau là-bas. Relance avec un START plus haut, et à la "
                "calibration accepte plus haut.") % (min(zs), max(zs)))
    # a step change far above the noise around the bad steps: the signal is
    # fine there, something made the reading jump for a moment
    idx = {r["z"]: i for i, r in enumerate(rows)}
    badz = set(zs)
    near = []
    for z in zs:
        i = idx[z]
        for r in rows[max(1, i - 6):i + 7]:
            if r["z"] not in badz and math.isfinite(r["delta"]):
                near.append(abs(r["delta"]))
    near.sort()
    local = near[len(near) // 2] if near else float("nan")
    if math.isfinite(local) and math.isfinite(res["noise"]) and local > 5 * res["noise"]:
        jumps = [r for r in rows if r["z"] in badz or rows.index(r) + 1 < len(rows)
                 and rows[rows.index(r) + 1]["z"] in badz]
        big = max((abs(r["delta"]) for r in jumps if math.isfinite(r["delta"])), default=0.0)
        return (T("Le signal est bon (vers %.2f mm il change de %.0f Hz par pas pour un bruit de "
                "%.1f Hz), mais la lecture a sauté d'un coup à %s mm (jusqu'à %.0f Hz) : une "
                "perturbation passagère, pas un manque de signal. Une seule suffit à faire "
                "refuser la calibration. Relance : si les pas en défaut changent de hauteur, "
                "c'est un parasite dans le temps (chauffe du plateau qui commute, "
                "ventilateur, moteur) ; s'ils restent à la même hauteur, c'est mécanique "
                "(axe Z, plateau).")
                % (zs[0], local, res["noise"], ", ".join("%.2f" % z for z in zs), big))
    if len(high_part) == len(zs):
        return (T("Les pas en défaut sont tous en haut (%.2f à %.2f mm) : loin du plateau la "
                "fréquence change moins d'un pas à l'autre que le bruit (%.1f Hz). Le "
                "signal est trop faible à cette distance : scanner trop haut par rapport à "
                "la buse, ou plaque peu conductrice. Kalico exige pourtant une hausse "
                "jusqu'à 4 mm au-dessus de la hauteur acceptée.")
                % (min(zs), max(zs), res["noise"]))
    return (T("Pas en défaut répartis de %.2f à %.2f mm (%d sur %d) : la mesure est bruitée "
            "partout (bruit %.1f Hz par pas). Cherche une perturbation : chauffe de la "
            "buse active, ventilateurs ou moteurs près du câble, câble ou connecteur du "
            "scanner.") % (min(zs), max(zs), len(zs), len(rows), res["noise"]))


def retake_heights(res):
    """Heights to read again: each failing step and the one above it (either
    of the two may be the one that jumped)."""
    rows = res["rows"]
    idx = {r["z"]: i for i, r in enumerate(rows)}
    out = set(res["missing"])
    for r in res["bad"]:
        i = idx[r["z"]]
        out.add(rows[i]["z"])
        if i + 1 < len(rows):
            out.add(rows[i + 1]["z"])
    return sorted(out)


def merge(steps, new):
    """Replace the readings of the steps nearest to each re-read height."""
    steps = [list(st) for st in steps]
    for z, freqs in new:
        i = min(range(len(steps)), key=lambda k: abs(steps[k][0] - z))
        steps[i][1] = list(freqs)
    return [tuple(st) for st in steps]


def calibration_text(rows, z0=0.0):
    """Kalico's [probe_eddy_current] calibrate value: z:freq, 3 per line."""
    parts = []
    for i, r in enumerate(rows):
        if not i % 3:
            parts.append("\n")
        parts.append("%.6f:%.3f" % (r["z"] - z0, r["freq"]))
        parts.append(",")
    parts.pop()
    return "".join(parts)


class IndxEddyCheck:
    def __init__(self, config):
        self.printer = config.get_printer()
        I18N.setup(self.printer)
        self.reactor = self.printer.get_reactor()
        try:
            cfg = self.printer.get_start_args().get("config_file", "")
            self.out_dir = os.path.join(os.path.dirname(cfg), "indx_auto_pa")
        except Exception:
            self.out_dir = None
        gcode = self.printer.lookup_object("gcode")
        gcode.register_command("INDX_EDDY_CHECK", self.cmd_INDX_EDDY_CHECK,
                               desc=T(self.cmd_INDX_EDDY_CHECK_help))

    cmd_INDX_EDDY_CHECK_help = (T("Refait les mesures de PROBE_EDDY_CURRENT_CALIBRATE et dit "
                                "où la fréquence n'augmente pas. CHIP= X= Y= START= SPEED= SAVE=1 RETRIES="))

    def _sample(self, eddy, start_pos, speed, offsets=None):
        """Same moves, timing and pairing as Kalico's do_calibration_moves.
        offsets: heights above start_pos to read (default: Kalico's 101)."""
        toolhead = self.printer.lookup_object("toolhead")
        kin = toolhead.get_kinematics()
        move = toolhead.manual_move
        msgs = []
        state = {"done": False}

        def handle_batch(msg):
            if state["done"]:
                return False
            msgs.append(msg)
            return True
        eddy.add_client(handle_batch)
        toolhead.dwell(1.0)
        req = (list(offsets) if offsets is not None
               else [i * SAMP_DIST for i in range(int(MAX_Z / SAMP_DIST) + 1)])
        times = []
        try:
            for zpos in req:
                hop = list(start_pos)
                hop[2] += zpos + 0.500
                move(hop, speed)
                nxt = list(start_pos)
                nxt[2] += zpos
                move(nxt, speed)
                t0 = toolhead.get_last_move_time() + 0.050
                t1 = t0 + 0.100
                toolhead.dwell(0.200)
                toolhead.flush_step_generation()
                spos = {s.get_name(): s.get_commanded_position() for s in kin.get_steppers()}
                times.append((t0, t1, kin.calc_position(spos)[2]))
            toolhead.dwell(1.0)
            toolhead.wait_moves()
        finally:
            state["done"] = True
        cal = {z: [] for _, _, z in times}
        step = 0
        for msg in msgs:
            for query_time, freq, _old_z in msg["data"]:
                while step < len(times) and query_time > times[step][1]:
                    step += 1
                if step < len(times) and query_time >= times[step][0]:
                    cal[times[step][2]].append(freq)
        return list(cal.items())

    def cmd_INDX_EDDY_CHECK(self, gcmd):
        chip = gcmd.get("CHIP", "scanner")
        eddy = self.printer.lookup_object("probe_eddy_current " + chip, None)
        if eddy is None or not hasattr(eddy, "add_client"):
            raise gcmd.error(T("INDX_EDDY_CHECK : pas de [probe_eddy_current %s]") % chip)
        toolhead = self.printer.lookup_object("toolhead")
        now = self.reactor.monotonic()
        homed = toolhead.get_status(now).get("homed_axes", "")
        if not all(a in homed for a in "xyz"):
            raise gcmd.error(T("INDX_EDDY_CHECK : fais G28 d'abord (Z0 de la cellule de charge)"))
        x = gcmd.get_float("X", 175.0)
        y = gcmd.get_float("Y", 175.0)
        save = gcmd.get_int("SAVE", 0, minval=0, maxval=1)
        start = gcmd.get_float("START", 0.2 if save else 0.3, minval=0.05, maxval=3.0)
        speed = gcmd.get_float("SPEED", 5.0, above=0.0)
        retries = gcmd.get_int("RETRIES", 3 if save else 0, minval=0, maxval=10)
        if save and start > 0.5:
            raise gcmd.error(T("INDX_EDDY_CHECK SAVE=1 : START au plus 0.5 mm, pour que la "
                             "calibration couvre les hauteurs de palpage et de scan"))
        notes = []
        ext = self.printer.lookup_object("extruder", None)
        if ext is not None:
            st = ext.get_status(now)
            if st.get("target"):
                notes.append(T("chauffe de la buse active (%.0f °C) : elle perturbe le scanner")
                             % st["target"])
        coil = self.printer.lookup_object("temperature_sensor %s_coil" % chip, None)
        if coil is not None:
            try:
                notes.append(T("bobine du scanner à %.1f °C") % coil.get_status(now)["temperature"])
            except Exception:
                pass
        xo, yo, _zo = eddy.calibration.pprobe.get_offsets() if getattr(
            getattr(eddy, "calibration", None), "pprobe", None) else (0.0, 0.0, 0.0)
        pos = toolhead.get_position()
        # up, over (scanner above X, Y), down to START: as the calibration does
        pos[2] = max(pos[2], start + 5.0)
        toolhead.manual_move(pos, speed)
        pos[0], pos[1] = x - xo, y - yo
        toolhead.manual_move(pos, 100.0)
        pos[2] = start
        toolhead.manual_move(pos, speed)
        gcmd.respond_info(T("INDX_EDDY_CHECK : scanner au-dessus de X%.1f Y%.1f (buse en "
                          "X%.1f Y%.1f), %d pas de %.2f à %.2f mm, environ 2 min...")
                          % (x, y, pos[0], pos[1], int(MAX_Z / SAMP_DIST) + 1, start,
                             start + MAX_Z))
        base = toolhead.get_position()
        steps = self._sample(eddy, base, speed)
        res = analyse(steps)
        first_bad = [r["z"] for r in res["bad"]]
        tries = 0
        while (res["bad"] or res["missing"]) and tries < retries:
            tries += 1
            again = retake_heights(res)
            new = self._sample(eddy, base, speed, [z - base[2] for z in again])
            steps = merge(steps, new)
            res = analyse(steps)
        path = self._write_csv(chip, res)
        rows = res["rows"]
        lines = [T("INDX_EDDY_CHECK %s : %d pas, bruit médian %.1f Hz par pas")
                 % (chip, len(rows), res["noise"])]
        lines += ["  " + n for n in notes]
        for target in (start, start + 0.2, start + 1.0, start + 2.0, start + 3.0, start + 4.0):
            r = min(rows, key=lambda r: abs(r["z"] - target))
            if r["n"]:
                lines.append(T("  z %.2f : %.0f Hz, %+.1f Hz par pas, bruit %.1f Hz")
                             % (r["z"], r["freq"], r["delta"] if math.isfinite(r["delta"])
                                else 0.0, r["std"]))
        bad = res["bad"]
        if tries:
            lines.append(T("  %d pas en défaut au premier passage (%s), relus %d fois : %s")
                         % (len(first_bad), ", ".join("%.2f" % z for z in first_bad[:12]),
                            tries, T("tous bons maintenant") if not bad and not res["missing"]
                            else T("toujours en défaut")))
        if bad:
            shown = ", ".join("%.2f" % r["z"] for r in bad[:12])
            lines.append(T("  %d pas où la fréquence n'augmente pas : %s%s")
                         % (len(bad), shown, "..." if len(bad) > 12 else ""))
        if not tries or bad or res["missing"]:
            lines.append(verdict(res, start))
        if save:
            if bad or res["missing"]:
                lines.append(T("Calibration NON enregistrée : des pas restent en défaut."))
            else:
                self._save(eddy, chip, rows)
                lines.append(
                    T("Calibration du scanner enregistrée (de %.2f à %.2f mm au-dessus du Z0 "
                    "de la cellule de charge, scanner en X%.1f Y%.1f) et appliquée. "
                    "SAVE_CONFIG pour la garder.") % (rows[0]["z"], rows[-1]["z"], x, y))
        if path:
            lines.append(T("Détail : %s") % path)
        gcmd.respond_info("\n".join(lines))
        pos = toolhead.get_position()
        pos[2] = start + 5.0
        toolhead.manual_move(pos, speed)

    def _save(self, eddy, chip, rows):
        cal = getattr(eddy, "calibration", None)
        if cal is not None and hasattr(cal, "load_calibration"):
            cal.load_calibration([[r["z"], r["freq"]] for r in rows])
        configfile = self.printer.lookup_object("configfile")
        configfile.set("probe_eddy_current " + chip, "calibrate", calibration_text(rows))

    def get_status(self, eventtime):
        # listed by Moonraker (printer.objects.list) so the Auto PA page knows
        # it can offer INDX_EDDY_CHECK SAVE=1
        return {}

    def _write_csv(self, chip, res):
        if not self.out_dir:
            return None
        try:
            os.makedirs(self.out_dir, exist_ok=True)
            path = os.path.join(self.out_dir, "eddy_check_%s_%s.csv"
                                % (chip, time.strftime("%Y%m%d-%H%M%S")))
            bad = {r["z"] for r in res["bad"]}
            with open(path, "w") as f:
                f.write("z_mm;n;freq_hz;std_hz;delta_hz;not_increasing\n")
                for r in res["rows"]:
                    f.write("%.4f;%d;%.3f;%.3f;%.3f;%d\n" % (
                        r["z"], r["n"], r["freq"], r["std"], r["delta"], r["z"] in bad))
            return path
        except Exception:
            logging.exception("indx_eddy_check: csv")
            return None


def load_config(config):
    return IndxEddyCheck(config)
