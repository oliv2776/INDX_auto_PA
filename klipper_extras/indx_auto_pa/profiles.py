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

NAME_RE = re.compile(r"^[A-Z0-9_+.\-]{1,40}$")
FILE_NAME = "profiles.json"
VERSION = 1


def clean_name(name):
    """'pla silk' -> 'PLA_SILK'. None when nothing usable is left."""
    n = re.sub(r"\s+", "_", (name or "").strip()).upper()
    return n if NAME_RE.match(n) else None


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class ProfileStore:
    def __init__(self, folder):
        self.path = os.path.join(folder, FILE_NAME)
        self.profiles = {}
        self.load()

    # -- file -----------------------------------------------------------
    def load(self):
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
            raise ValueError("nom de profil invalide : un mot, lettres, chiffres, _ - + . "
                             "(40 au plus)")
        p = self.profiles.get(n)
        if p is None:
            p = {"name": n, "material": clean_name(material) or n, "created": _now()}
            self.profiles[n] = p
        elif material and clean_name(material):
            p["material"] = clean_name(material)
        return p

    # -- changes (each saves) -------------------------------------------
    def record_pa(self, name, k, temp=None, material=None, nozzle=None, vfr=None,
                  result=None, spread=None, source="mesure"):
        p = self._entry(name, material)
        p["pa"] = {"k": round(float(k), 5), "temp": temp, "vfr": vfr, "result": result,
                   "spread": spread, "source": source, "date": _now()}
        if nozzle:
            p["nozzle"] = nozzle
        if temp and not p.get("temp"):
            p["temp"] = temp          # the first measurement sets it
        p["updated"] = _now()
        self.save()
        return p

    def record_flow(self, name, max_flow, temp=None, material=None, nozzle=None,
                    limit=None, fan=None, result=None, source="mesure"):
        p = self._entry(name, material)
        p["flow"] = {"max_flow": round(float(max_flow), 2), "limit": limit, "temp": temp,
                     "fan": fan, "result": result, "source": source, "date": _now()}
        if nozzle:
            p["nozzle"] = nozzle
        if temp and not p.get("temp"):
            p["temp"] = temp
        p["updated"] = _now()
        self.save()
        return p

    def record_retract(self, name, length, speed=None, temp=None, material=None,
                       nozzle=None, result=None, source="mesure"):
        p = self._entry(name, material)
        p["retract"] = {"length": round(float(length), 3), "speed": speed, "temp": temp,
                        "result": result, "source": source, "date": _now()}
        if nozzle:
            p["nozzle"] = nozzle
        p["updated"] = _now()
        self.save()
        return p

    def record_temps(self, name, rows, chosen, target=None, material=None, apply=True):
        """INDX_FLOW_TEMPS: the max flow at each temperature tested; with apply,
        the chosen one becomes the profile's temperature."""
        p = self._entry(name, material)
        p["temps"] = {"rows": [{k: r.get(k) for k in ("temp", "max_flow", "limit", "source",
                                                       "above_range", "result", "error")}
                               for r in rows],
                      "chosen": chosen, "target": target, "date": _now()}
        if apply and chosen:
            p["temp"] = chosen
        p["updated"] = _now()
        self.save()
        return p

    def edit(self, name, material=None, temp=None, nozzle=None, note=None,
             k=None, max_flow=None, clear_pa=False, clear_flow=False):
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
        if k is not None:
            self.record_pa(p["name"], k, temp=temp if temp is not None else p.get("temp"),
                           source="manuel")
        if max_flow is not None:
            self.record_flow(p["name"], max_flow,
                             temp=temp if temp is not None else p.get("temp"), source="manuel")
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
        return dict(self.profiles)
