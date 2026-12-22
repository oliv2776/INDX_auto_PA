# INDX auto PA - filament profiles
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# One profile per filament: the pressure advance and the max flow measured
# for it (or typed in), with the temperature and nozzle they were measured
# at. Kept in <results_dir>/profiles.json.
#
# Names follow INDX's material names (the presets of LOAD_FILAMENT and what
# INDX records as loaded in a tool): one word, upper case. INDX's own
# presets cannot hold these values: INDX_FILAMENT_PRESET rebuilds a preset
# from its own fields only, so anything added to it would be lost at the
# next edit.
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
import json
import logging
import os
import re
import time
from .i18n import T

NAME_RE = re.compile(r"^[A-Z0-9_+.\-]{1,40}$")
FILE_NAME = "profiles.json"
VERSION = 1


def clean_name(name):
    """'pla silk' -> 'PLA_SILK'. None when nothing usable is left."""
    n = re.sub(r"\s+", "_", (name or "").strip()).upper()
    return n if NAME_RE.match(n) else None


BRAND_FIELDS = ("brand", "product", "temp_min", "temp_max", "bed_min", "bed_max",
                "density", "ofd", "orca")


def range_warning(p, temp):
    """A sentence when temp is outside the manufacturer's range of the
    profile's brand, else None."""
    b = (p or {}).get("brand") or {}
    lo, hi = b.get("temp_min"), b.get("temp_max")
    if temp is None or (lo is None and hi is None):
        return None
    who = " ".join(x for x in (b.get("brand"), b.get("product")) if x) or T("le fabricant")
    rng = "%s-%s °C" % ("%.0f" % lo if lo is not None else "?", "%.0f" % hi if hi is not None else "?")
    if lo is not None and temp < lo - 0.5:
        return T("%.0f °C est sous la plage de %s (%s)") % (temp, who, rng)
    if hi is not None and temp > hi + 0.5:
        return T("%.0f °C est au-dessus de la plage de %s (%s)") % (temp, who, rng)
    return None


def range_temps(base, lo, hi, step=5.0, span=10.0):
    """INDX_FLOW_TEMPS' default temperatures: base-span..base+span by step,
    kept inside the manufacturer's range [lo, hi] when there is one (the
    window slides inside it, so five stay when the range is wide enough);
    base defaults to the middle of the range (rounded to 5)."""
    if base is None and lo is not None and hi is not None:
        base = 5.0 * round((lo + hi) / 10.0)
    if base is None:
        return []
    temps = [base + d for d in (-span, -span / 2, 0.0, span / 2, span)]
    # a window that would leave the range slides back into it (a base at the
    # end of the range, e.g. the temperature picked last time), keeping five
    if lo is not None and hi is not None and hi - lo >= 2 * span - 0.5:
        start = min(max(base - span, lo), hi - 2 * span)
        temps = [start + i * step for i in range(int(round(2 * span / step)) + 1)]
    if lo is not None:
        temps = [t for t in temps if t >= lo - 0.5]
    if hi is not None:
        temps = [t for t in temps if t <= hi + 0.5]
    if len(temps) < 2 and lo is not None and hi is not None and hi - lo >= step:
        n = int((hi - lo) // step)
        temps = [lo + i * (hi - lo) / max(1, min(n, 4)) for i in range(min(n, 4) + 1)]
        temps = [5.0 * round(t / 5.0) for t in temps]
    return sorted(set(temps))


def _set_nozzle(p, nozzle):
    if nozzle and not p.get("nozzle"):
        p["nozzle"] = nozzle


def nozzle_differs(p, nozzle):
    """The profile is for another nozzle than this one (both known)."""
    try:
        return bool(nozzle and p.get("nozzle")) and abs(float(nozzle) - float(p["nozzle"])) > 0.01
    except (TypeError, ValueError):
        return False


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class ProfileStore:
    def __init__(self, folder):
        self.path = os.path.join(folder, FILE_NAME)
        self.profiles = {}
        self._snapshot = None
        self.load()

    # -- file -----------------------------------------------------------
    def load(self):
        self._snapshot = None
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            profs = data.get("profiles", {}) if isinstance(data, dict) else {}
            self.profiles = {k: v for k, v in profs.items()
                             if isinstance(v, dict) and clean_name(k) == k}
        except FileNotFoundError:
            self.profiles = {}
        except (OSError, ValueError):
            logging.exception("indx_auto_pa: %s unreadable, profiles start empty", self.path)
            # keep the unreadable file for the user, write next to it
            try:
                os.replace(self.path, self.path + ".bad")
            except OSError:
                pass
            self.profiles = {}

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": VERSION, "profiles": self.profiles}, f,
                      indent=1, ensure_ascii=False, sort_keys=True)
        os.replace(tmp, self.path)
        self._snapshot = None

    # -- access ---------------------------------------------------------
    def get(self, name):
        n = clean_name(name)
        return self.profiles.get(n) if n else None

    def find(self, name=None, material=None):
        """The profile called name, else the first one of that material."""
        p = self.get(name) if name else None
        if p is None and material:
            m = clean_name(material)
            p = self.get(m)
            if p is None:
                for key in sorted(self.profiles):
                    if self.profiles[key].get("material") == m:
                        p = self.profiles[key]
                        break
        return p

    def _entry(self, name, material=None):
        n = clean_name(name)
        if not n:
            raise ValueError(T("nom de profil invalide : un mot, lettres, chiffres, _ - + . "
                             "(40 au plus)"))
        p = self.profiles.get(n)
        if p is None:
            p = {"name": n, "material": clean_name(material) or n, "created": _now()}
            self.profiles[n] = p
        elif material and clean_name(material):
            p["material"] = clean_name(material)
        return p

    # -- changes (each saves) -------------------------------------------
    # A measurement keeps the nozzle it was made with; the profile's nozzle
    # (chosen when it is created, or by the first measurement) is not
    # changed by a measurement with another one: a filament on two nozzles
    # wants two profiles.
    def record_pa(self, name, k, temp=None, material=None, nozzle=None, vfr=None,
                  result=None, spread=None, source="mesure"):
        p = self._entry(name, material)
        p["pa"] = {"k": round(float(k), 5), "temp": temp, "vfr": vfr, "result": result,
                   "spread": spread, "source": source, "nozzle": nozzle, "date": _now()}
        _set_nozzle(p, nozzle)
        if temp and not p.get("temp"):
            p["temp"] = temp          # the first measurement sets it
        p["updated"] = _now()
        self.save()
        return p

    def record_known_k(self, name, value, measured=None, estimates=None, result=None,
                       temp=None):
        """A K validated on a print (Orca's PA test, a part...): the profile's K,
        and, with the measurement it is compared with, a pair for the
        calibration of the measured K (calib.py)."""
        p = self._entry(name)
        old = p.get("pa") or {}
        p["known_k"] = {"value": round(float(value), 5), "measured": measured,
                        "estimates": dict(estimates or {}), "result": result,
                        "temp": temp, "date": _now()}
        p["pa"] = {"k": round(float(value), 5), "temp": temp or old.get("temp"),
                   "vfr": old.get("vfr"), "result": old.get("result"),
                   "spread": None, "source": "impression", "nozzle": old.get("nozzle"),
                   "measured": measured, "date": _now()}
        p["updated"] = _now()
        self.save()
        return p

    def clear_known_k(self, name):
        p = self._entry(name)
        p.pop("known_k", None)
        p["updated"] = _now()
        self.save()
        return p

    def record_pa_model(self, name, points, accel, temp=None, nozzle=None):
        """K measured at several fast flows: Orca's adaptive pressure advance.
        points: [{"flow": mm3/s, "k": K, "result": id}]."""
        p = self._entry(name)
        p["pa_model"] = {"points": sorted(points, key=lambda x: x["flow"]),
                         "accel": accel, "temp": temp, "nozzle": nozzle, "date": _now()}
        _set_nozzle(p, nozzle)
        p["updated"] = _now()
        self.save()
        return p

    def record_flow(self, name, max_flow, temp=None, material=None, nozzle=None,
                    limit=None, fan=None, result=None, source="mesure", external=None):
        p = self._entry(name, material)
        p["flow"] = {"max_flow": round(float(max_flow), 2), "limit": limit, "temp": temp,
                     "fan": fan, "result": result, "source": source, "nozzle": nozzle, "date": _now()}
        if external is not None:
            p["flow"]["external"] = round(float(external), 1)
        _set_nozzle(p, nozzle)
        if temp and not p.get("temp"):
            p["temp"] = temp
        p["updated"] = _now()
        self.save()
        return p

    def record_heat(self, name, dhc, temp=None, material=None, preset=None):
        """INDX_FILAMENT_HEAT: density x heat capacity (J/cm3/K) measured for
        this filament, kept to put it back after a load (which sets INDX's
        preset); preset: the preset's product, to compare."""
        p = self._entry(name, material)
        p["heat"] = {"dhc": round(float(dhc), 4), "temp": temp, "preset": preset, "date": _now()}
        p["updated"] = _now()
        self.save()
        return p

    def record_retract(self, name, length, speed=None, temp=None, material=None,
                       nozzle=None, result=None, source="mesure"):
        p = self._entry(name, material)
        p["retract"] = {"length": round(float(length), 3), "speed": speed, "temp": temp,
                        "result": result, "source": source, "nozzle": nozzle, "date": _now()}
        _set_nozzle(p, nozzle)
        p["updated"] = _now()
        self.save()
        return p

    def record_temps(self, name, rows, chosen, target=None, material=None, apply=True, nozzle=None):
        """INDX_FLOW_TEMPS: the max flow at each temperature tested; with apply,
        the chosen one becomes the profile's temperature."""
        p = self._entry(name, material)
        p["temps"] = {"rows": [{k: r.get(k) for k in ("temp", "max_flow", "limit", "source",
                                                       "above_range", "result", "error")}
                               for r in rows],
                      "chosen": chosen, "target": target, "nozzle": nozzle, "date": _now(),
                      "applied": bool(apply and chosen)}
        _set_nozzle(p, nozzle)
        if apply and chosen:
            p["temp"] = chosen
        p["updated"] = _now()
        self.save()
        return p

    def set_temps_result(self, name, result):
        """The INDX_FLOW_TEMPS series report the profile's temperatures come from."""
        p = self.get(name)
        if p is None or not p.get("temps"):
            return None
        p["temps"]["result"] = result
        self.save()
        return p

    def use_temp(self, name, temp, result=None, material=None):
        """A temperature picked from an INDX_FLOW_TEMPS series becomes the
        profile's temperature (and the series' chosen one)."""
        p = self._entry(name, material)
        tt = p.get("temps")
        if tt is not None and (result is None or tt.get("result") in (None, result)):
            tt["chosen"] = temp
            tt["applied"] = True
            if result:
                tt["result"] = result
        p["temp"] = temp
        p["updated"] = _now()
        self.save()
        return p

    def set_brand(self, name, material=None, **fields):
        """The filament's brand and the manufacturer's data, from the Open
        Filament Database (picked in the web page) or typed: brand, product,
        temp_min, temp_max, bed_min, bed_max, density, ofd (its API path),
        orca (the OrcaSlicer system profile to inherit from). None leaves a
        field as it is, "" clears it."""
        p = self._entry(name, material)
        b = dict(p.get("brand") or {})
        for k in BRAND_FIELDS:
            if k not in fields or fields[k] is None:
                continue
            v = fields[k]
            if v == "":
                b.pop(k, None)
            else:
                b[k] = v
        lo, hi = b.get("temp_min"), b.get("temp_max")
        if lo is not None and hi is not None and lo > hi:
            raise ValueError(T("plage de température inversée (%s > %s)") % (lo, hi))
        if b:
            b["date"] = _now()
            p["brand"] = b
        else:
            p.pop("brand", None)
        p["updated"] = _now()
        self.save()
        return p

    def edit(self, name, material=None, temp=None, nozzle=None, note=None,
             k=None, max_flow=None, clear_pa=False, clear_flow=False, clear_brand=False,
             flow_ratio=None, clear_flow_ratio=False, retract=None, retract_speed=None,
             clear_retract=False, clear_pa_model=False):
        p = self._entry(name, material)
        if temp is not None:
            p["temp"] = temp
        if nozzle is not None:
            p["nozzle"] = nozzle
        if note is not None:
            p["note"] = note
        if clear_pa:
            p.pop("pa", None)
        if clear_flow:
            p.pop("flow", None)
        if clear_brand:
            p.pop("brand", None)
        if clear_flow_ratio:
            p.pop("flow_ratio", None)
        if clear_retract:
            p.pop("retract", None)
        if clear_pa_model:
            p.pop("pa_model", None)
        if flow_ratio is not None:
            # measured by hand (Orca's flow rate test): Auto PA cannot measure it
            p["flow_ratio"] = {"value": round(float(flow_ratio), 4), "source": "manuel",
                               "date": _now()}
        if k is not None:
            self.record_pa(p["name"], k, temp=temp if temp is not None else p.get("temp"),
                           source="manuel")
        if max_flow is not None:
            self.record_flow(p["name"], max_flow,
                             temp=temp if temp is not None else p.get("temp"), source="manuel")
        if retract is not None:
            self.record_retract(p["name"], retract, speed=retract_speed,
                                temp=temp if temp is not None else p.get("temp"), source="manuel")
        p["updated"] = _now()
        self.save()
        return p

    def record_flow_test(self, name, info, material=None):
        """INDX_FLOW_RATIO_TEST: the test file made for this filament (its
        blocks and their flow ratios), until one is picked."""
        p = self._entry(name, material)
        p["flow_test"] = dict(info, date=_now())
        p["updated"] = _now()
        self.save()
        return p

    def record_flow_ratio(self, name, value, block=None, test=None, temp=None):
        """The flow ratio of the test's smoothest block."""
        p = self._entry(name)
        p["flow_ratio"] = {"value": round(float(value), 4), "source": "test", "block": block,
                           "test": test, "temp": temp, "date": _now()}
        ft = p.get("flow_test")
        if ft:
            ft["picked"] = block
        p["updated"] = _now()
        self.save()
        return p

    def delete(self, name):
        n = clean_name(name)
        if not n or n not in self.profiles:
            return False
        del self.profiles[n]
        self.save()
        return True

    def status(self):
        """A copy made after each change: Klipper sends a status field again
        only when it differs from the last one sent, and a profile changed
        in place would compare equal to itself."""
        if self._snapshot is None:
            self._snapshot = json.loads(json.dumps(self.profiles))
        return self._snapshot
