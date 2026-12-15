# INDX_RETRACT_TEST analysis: how much retraction relieves the nozzle pressure
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# While the filament is pushed at a steady flow, the load cell reads the
# extrusion force, which follows the pressure in the nozzle. When the
# extruder stops, that pressure decays only slowly: the melt keeps oozing.
# A retraction pulls the filament back and drops the pressure at once; long
# enough, the force falls to the no-flow reading (or below: suction).
#
# The test extrudes, retracts R, holds, de-retracts, for a series of R. For
# each R it compares the force just after the retraction with the steady
# force before it: the residual pressure, in % of the steady one. The
# shortest R that brings it under the threshold (and keeps it there for the
# longer R) is the retraction that relieves the nozzle. It is measured in the
# air: a print adds travel, Z hop and wipe, so it is a starting value to
# confirm with a stringing test.
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np
from .i18n import T

EARLY = (0.05, 0.35)     # residual window after the retraction ends (s)
STEADY_LAST = 1.0        # steady window: the last second of extrusion


@dataclass
class RetractCycle:
    length: float            # retraction (mm)
    ext_start: float = 0.0   # times relative to the capture origin (s)
    ret_start: float = 0.0
    hold_start: float = 0.0  # = end of the retraction
    deret_start: float = 0.0
    steady: float = float("nan")          # pressure-like force (g), > 0
    residual: float = float("nan")        # early window after the retraction (g)
    residual_late: float = float("nan")   # end of the hold (g)
    residual_pct: float = float("nan")
    residual_late_pct: float = float("nan")
    rise_ms: Optional[float] = None       # restart: time to 90 % of steady (the next extrusion)


@dataclass
class RetractResult:
    cycles: List[RetractCycle]
    tare: float
    sign: float
    noise: float
    threshold_pct: float
    recommended: Optional[float] = None
    above_range: bool = False
    notes: List[str] = field(default_factory=list)


def _win(t, f, a, b):
    m = (t >= a) & (t <= b)
    return f[m]


def analyse_retract(t, force, tare_window, cycles, hold, threshold_pct=5.0,
                    sensor_delay=0.0):
    t = np.asarray(t, dtype=float) - float(sensor_delay)
    f = np.asarray(force, dtype=float)
    tw = _win(t, f, *tare_window)
    if len(tw) < 5:
        raise ValueError(T("pas assez d'échantillons dans la fenêtre de tare"))
    tare = float(np.median(tw))
    noise = float(np.std(tw))
    # the sign of the extrusion force on this load cell (negative on the INDX)
    deltas = []
    for c in cycles:
        s = _win(t, f, c.ret_start - STEADY_LAST, c.ret_start - 0.05)
        if len(s):
            deltas.append(float(np.median(s)) - tare)
    if not deltas:
        raise ValueError(T("aucune fenêtre d'extrusion mesurée"))
    sign = 1.0 if np.median(deltas) >= 0 else -1.0
    p = sign * (f - tare)
    notes = []
    for i, c in enumerate(cycles):
        s = _win(t, p, c.ret_start - STEADY_LAST, c.ret_start - 0.05)
        c.steady = float(np.median(s)) if len(s) else float("nan")
        e = _win(t, p, c.hold_start + EARLY[0], min(c.hold_start + EARLY[1], c.deret_start))
        c.residual = float(np.mean(e)) if len(e) else float("nan")
        late = _win(t, p, c.hold_start + 0.6 * hold, c.deret_start - 0.02)
        c.residual_late = float(np.mean(late)) if len(late) else float("nan")
        if c.steady > 0:
            c.residual_pct = 100.0 * c.residual / c.steady
            c.residual_late_pct = 100.0 * c.residual_late / c.steady
        # restart after this cycle's de-retraction: the next extrusion
        if i + 1 < len(cycles):
            nxt = cycles[i + 1]
            m = (t >= nxt.ext_start) & (t <= nxt.ret_start)
            if np.any(m) and c.steady > 0:
                tt, pp = t[m], p[m]
                hit = np.nonzero(pp >= 0.9 * c.steady)[0]
                if len(hit):
                    c.rise_ms = round(1000.0 * float(tt[hit[0]] - nxt.ext_start), 0)
    steadies = [c.steady for c in cycles if np.isfinite(c.steady)]
    if not steadies or np.median(steadies) < max(5.0, 5.0 * noise):
        notes.append(T("force d'extrusion trop faible devant le bruit (%.1f g) : monte FLOW")
                     % noise)
    # shortest length under the threshold that stays under it for the longer ones
    rec = None
    ok = [np.isfinite(c.residual_pct) and c.residual_pct <= threshold_pct for c in cycles]
    for i in range(len(cycles)):
        if all(ok[i:]):
            rec = cycles[i].length
            break
    res = RetractResult(cycles=cycles, tare=tare, sign=sign, noise=noise,
                        threshold_pct=threshold_pct, recommended=rec, notes=notes)
    if rec is None:
        res.above_range = True
        notes.append(T("la pression reste au-dessus de %.0f %% même à %.2f mm : "
                     "relance avec des longueurs plus grandes") % (threshold_pct, cycles[-1].length))
    elif rec == cycles[0].length and cycles[0].length == 0.0:
        notes.append(T("sans rétraction, la pression retombe déjà : ce filament suinte peu"))
    zero = [c for c in cycles if c.length == 0.0 and np.isfinite(c.residual_pct)]
    if zero:
        notes.append(T("sans rétraction, il reste %.0f %% de la pression juste après l'arrêt "
                     "(%.0f %% une seconde plus tard) : c'est ce qui suinte")
                     % (zero[0].residual_pct, zero[0].residual_late_pct))
    return res
