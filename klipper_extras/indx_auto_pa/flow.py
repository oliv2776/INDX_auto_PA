# INDX auto PA - maximum volumetric flow from the load cell
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# Port of the Max Flow module of CNC Kitchen's PrusaPATuner (AGPL-3.0,
# https://github.com/CNCKitchen/PrusaPATuner, flow_analysis.py), without
# scipy, for a sweep whose level times are known exactly (Klippy lookahead
# callbacks), so no sweep detection is needed.
#
# The physics (PrusaPATuner's notes):
#   * while the hotend keeps up, the steady force follows a sub-linear power
#     law F(Q) = a*Q^b + c (b < 1, shear-thinning melt);
#   * when it can't melt fast enough, the force breaks UPWARD off that curve;
#   * the per-level force spread rises sharply at the onset, usually before
#     the mean breaks and before the extruder skips;
#   * a skip shows as the mean force COLLAPSING.
# Added here: the heater. Kalico reads the nozzle temperature and the heater
# power; a heater at full power or a nozzle falling below its target is a
# melt limit too.
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from .i18n import T

DEFAULT_DERATE = 0.15
N_SIGMA = 4.0
VAR_FACTOR = 3.0
COLLAPSE_FRAC = 0.15
REL_TOL = 0.10
FIT_FRAC = 0.45
MIN_FIT_POINTS = 5
TEMP_DROP = 3.0         # deg C below target, mean of the measured window
# first signs, for the outer walls (Orca's "max external volumetric speed":
# the surface loses its gloss before the walls deform): half the deviation
# band, twice the quiet spread, 1.5 deg C below the target
EARLY_SIGMA = 2.0
EARLY_REL_TOL = 0.05
EARLY_VAR_FACTOR = 2.0
EARLY_TEMP_DROP = 1.5
POWER_SAT = 0.97        # heater PWM that counts as saturated
POWER_CUT = 0.05        # mean PWM under this with the nozzle cooling: heater cut

# French; T() at use, in the language of the moment
MARKER_LABELS = {
    "deviation": "force au-dessus de la courbe",
    "variance": "force instable (écart-type)",
    "heater": "chauffe saturée / buse qui refroidit",
    "model": "écart au modèle de chauffe (Kalico)",
    "collapse": "effondrement (l'extrudeur saute)",
}


@dataclass
class FlowLevel:
    flow: float             # mm3/s
    feed: float             # mm/s of filament
    t_start: float          # s, relative to the sweep time origin
    t_end: float
    n_samples: int = 0
    force_mean: float = float("nan")
    force_std: float = float("nan")
    force_median: float = float("nan")
    temp_mean: float | None = None
    temp_min: float | None = None
    power_mean: float | None = None
    gap_mean: float | None = None   # Kalico's INDX heater model minus the reading, C
    gap_max: float | None = None


@dataclass
class FlowFit:
    a: float
    b: float
    c: float
    n_points: int
    fit_max_flow: float
    residual_std: float
    r_squared: float

    def eval(self, q):
        return self.a * np.power(q, self.b) + self.c


@dataclass
class FlowResult:
    levels: list = field(default_factory=list)
    tare: float = 0.0
    force_sign: float = 1.0
    sample_rate_hz: float = 0.0
    fit: FlowFit | None = None
    deviation_flow: float | None = None
    variance_onset_flow: float | None = None
    heater_flow: float | None = None
    model_flow: float | None = None        # the heater model's gap at its stop line
    heater_cut: bool = False
    collapse_flow: float | None = None
    limit_flow: float | None = None        # earliest soft marker
    limit_source: str = ""
    recommended_max_flow: float | None = None
    early_flow: float | None = None        # first sign, for the outer walls
    recommended_external: float | None = None
    above_range: bool = False              # no breakdown up to the last level
    derate: float = DEFAULT_DERATE
    notes: list = field(default_factory=list)

    def markers(self):
        return {"deviation": self.deviation_flow, "variance": self.variance_onset_flow,
                "heater": self.heater_flow, "model": self.model_flow,
                "collapse": self.collapse_flow}


def fit_power_law(q, f):
    """F = a*Q^b + c with a >= 0 and 0.05 <= b <= 2: a linear least squares
    for (a, c) at each b of a grid, refined around the best b. Returns
    (a, b, c, residual_std, r_squared) or None."""
    q = np.asarray(q, dtype=float)
    f = np.asarray(f, dtype=float)
    if len(q) < 3 or np.any(q <= 0):
        return None

    def solve(b):
        x = np.power(q, b)
        A = np.vstack([x, np.ones_like(x)]).T
        (a, c), *_ = np.linalg.lstsq(A, f, rcond=None)
        if a < 0:
            a, c = 0.0, float(np.mean(f))
        r = f - (a * x + c)
        return float(np.sum(r * r)), float(a), float(c)

    best = None
    for b in np.linspace(0.05, 2.0, 196):
        sse, a, c = solve(b)
        if best is None or sse < best[0]:
            best = (sse, a, float(b), c)
    for b in np.linspace(max(0.05, best[2] - 0.01), min(2.0, best[2] + 0.01), 41):
        sse, a, c = solve(b)
        if sse < best[0]:
            best = (sse, a, float(b), c)
    sse, a, b, c = best
    resid = f - (a * np.power(q, b) + c)
    residual_std = float(np.std(resid, ddof=1)) if len(resid) > 1 else 0.0
    ss_tot = float(np.sum((f - np.mean(f)) ** 2)) or 1.0
    return a, b, c, residual_std, 1.0 - sse / ss_tot


def analyse_flow(t, force, levels, tare_window, settle_frac=0.5,
                 heater_t=None, heater_temp=None, heater_target=None,
                 heater_power=None, sensor_delay=0.0, derate=DEFAULT_DERATE,
                 n_sigma=N_SIGMA, var_factor=VAR_FACTOR,
                 collapse_frac=COLLAPSE_FRAC, rel_tol=REL_TOL,
                 temp_drop=TEMP_DROP, power_sat=POWER_SAT,
                 heater_gap_t=None, heater_gap=None, gap_limit=None, model_stop=False):
    """t, force: load cell samples (t relative to the sweep origin).
    levels: list of FlowLevel with flow, feed, t_start, t_end filled.
    tare_window: (t0, t1) with no extrusion, just before the first level.
    heater_*: optional arrays sampled during the sweep (same time origin).
    heater_gap_t, heater_gap: Kalico's INDX heater model minus the reading;
    gap_limit: the gap that limits the flow (the sweep stops there, before
    the INDX heat watch and Kalico's shutdown); model_stop: the sweep stopped
    on it (its last level is then the model's limit)."""
    t = np.asarray(t, dtype=float) - sensor_delay
    force = np.asarray(force, dtype=float)
    order = np.argsort(t, kind="stable")
    t, force = t[order], force[order]
    res = FlowResult(levels=list(levels), derate=derate)
    notes = res.notes
    if len(t) > 1:
        dt = float(np.median(np.diff(t)))
        res.sample_rate_hz = 1.0 / dt if dt > 0 else 0.0

    m = (t >= tare_window[0]) & (t < tare_window[1])
    if int(m.sum()) >= 8:
        res.tare = float(np.median(force[m]))
    else:
        res.tare = float(np.median(force[: max(1, min(len(force), 20))]))
        notes.append(T("fenêtre de tare trop courte : tare sur le début de la capture"))

    raw_means = []
    for lv in res.levels:
        w = lv.t_end - lv.t_start
        mm = (t >= lv.t_start + settle_frac * w) & (t < lv.t_end)
        vals = force[mm] - res.tare
        lv.n_samples = int(vals.size)
        raw_means.append(float(np.mean(vals)) if vals.size else float("nan"))
    finite = [v for v in raw_means if math.isfinite(v)]
    # The INDX reads extrusion as a force drop: orient so it reads positive.
    res.force_sign = -1.0 if finite and np.median(finite) < 0 else 1.0
    if res.force_sign < 0:
        notes.append(T("force inversée : sur cette cellule l'extrusion fait baisser "
                     "la mesure (normal sur l'INDX)"))

    have_heater = heater_t is not None and heater_temp is not None and len(heater_t) > 0
    if have_heater:
        heater_t = np.asarray(heater_t, dtype=float)
        heater_temp = np.asarray(heater_temp, dtype=float)
        heater_target = (np.asarray(heater_target, dtype=float)
                         if heater_target is not None else None)
        heater_power = (np.asarray(heater_power, dtype=float)
                        if heater_power is not None else None)
    have_gap = heater_gap_t is not None and heater_gap is not None and len(heater_gap_t) > 0
    if have_gap:
        heater_gap_t = np.asarray(heater_gap_t, dtype=float)
        heater_gap = np.asarray(heater_gap, dtype=float)
    for lv in res.levels:
        w = lv.t_end - lv.t_start
        t0 = lv.t_start + settle_frac * w
        if have_gap:
            gm = (heater_gap_t >= lv.t_start) & (heater_gap_t < lv.t_end)
            if int(gm.sum()):
                lv.gap_mean = float(np.mean(heater_gap[gm]))
                lv.gap_max = float(np.max(heater_gap[gm]))
        mm = (t >= t0) & (t < lv.t_end)
        vals = (force[mm] - res.tare) * res.force_sign
        if vals.size >= 3:
            lv.force_mean = float(np.mean(vals))
            lv.force_std = float(np.std(vals, ddof=1))
            lv.force_median = float(np.median(vals))
        elif vals.size:
            lv.force_mean = lv.force_median = float(np.mean(vals))
        if have_heater:
            hm = (heater_t >= t0) & (heater_t < lv.t_end)
            if int(hm.sum()):
                lv.temp_mean = float(np.mean(heater_temp[hm]))
                lv.temp_min = float(np.min(heater_temp[hm]))
                if heater_power is not None:
                    lv.power_mean = float(np.mean(heater_power[hm]))

    valid = sorted([lv for lv in res.levels if math.isfinite(lv.force_mean)],
                   key=lambda lv: lv.flow)
    if len(valid) < 4:
        notes.append(T("seulement %d paliers mesurés : pas de détection (la cellule "
                     "de charge a-t-elle envoyé des mesures ?)") % len(valid))
        return res
    q = np.array([lv.flow for lv in valid])
    fmean = np.array([lv.force_mean for lv in valid])
    fstd = np.array([lv.force_std if math.isfinite(lv.force_std) else 0.0 for lv in valid])

    # (1) upward deviation from the power law fitted on the low flows
    n_fit = min(len(valid), max(MIN_FIT_POINTS, int(round(FIT_FRAC * len(valid)))))
    fr = fit_power_law(q[:n_fit], fmean[:n_fit])
    if fr is not None:
        a, b, c, rstd, r2 = fr
        res.fit = FlowFit(a, b, c, n_fit, float(q[n_fit - 1]), rstd, r2)
        notes.append(T("courbe de base F = %.3g·Q^%.2f + %.3g sur %d paliers (R² %.3f)")
                     % (a, b, c, n_fit, r2))
        prev = False
        for i in range(n_fit, len(valid)):
            pred = float(res.fit.eval(q[i]))
            band = max(n_sigma * rstd, rel_tol * abs(pred))
            exceed = (fmean[i] - pred) > band
            if exceed and prev:
                res.deviation_flow = float(q[i - 1])
                break
            prev = exceed
    else:
        notes.append(T("ajustement de la courbe de base impossible"))

    # (2) spread rising above the quiet low-flow spread
    quiet = fstd[:n_fit]
    quiet = quiet[quiet > 0]
    if quiet.size:
        base_noise = float(np.median(quiet))
        thr = var_factor * base_noise
        for i in range(n_fit, len(valid)):
            if fstd[i] > thr:
                res.variance_onset_flow = float(q[i])
                break
        notes.append(T("bruit des bas débits %.1f g ; seuil d'instabilité %.1f g")
                     % (base_noise, thr))

    # (3) heater: full power, or the nozzle below its target
    if have_heater:
        tgt = float(np.median(heater_target)) if heater_target is not None and len(heater_target) else None
        for lv in valid:
            drop = (tgt is not None and lv.temp_mean is not None
                    and lv.temp_mean < tgt - temp_drop)
            sat = lv.power_mean is not None and lv.power_mean >= power_sat
            if drop or sat:
                res.heater_flow = lv.flow
                cut = drop and lv.power_mean is not None and lv.power_mean < POWER_CUT
                if cut:
                    res.heater_cut = True
                    notes.append(
                        T("chauffe coupée à %.1f mm³/s : puissance %.0f %% avec la buse "
                        "%.1f °C sous la consigne. La tête a arrêté de chauffer, ce n'est "
                        "pas un manque de puissance : cherche la cause dans klippy.log")
                        % (lv.flow, 100 * lv.power_mean, tgt - lv.temp_mean))
                else:
                    notes.append(T("chauffe : %s à %.1f mm³/s") % (
                        T("buse %.1f °C sous la consigne") % (tgt - lv.temp_mean) if drop
                        else T("puissance %.0f %%") % (100 * lv.power_mean), lv.flow))
                break

    # (3b) Kalico's INDX heater model: the power melts more filament than its
    # filament term expects, its temperature runs ahead of the reading; past
    # max_model_error the INDX heat watch sets the target to 0, then Kalico
    # shuts down. A ceiling for prints too, until the filament is measured.
    if gap_limit is not None and valid:
        for lv in valid:
            if lv.gap_max is not None and lv.gap_max >= gap_limit:
                res.model_flow = lv.flow
                break
        if res.model_flow is None and model_stop:
            res.model_flow = valid[-1].flow
        if res.model_flow is not None:
            g = next((lv.gap_max for lv in valid if lv.flow == res.model_flow), None)
            notes.append(T("écart au modèle de chauffe de Kalico : %s à %.1f mm³/s (arrêt à "
                         "%.0f °C d'écart). La chauffe suit, c'est le modèle qui attend la buse "
                         "plus chaude : il ne connaît pas assez ce filament")
                         % ("%.0f °C" % g if g is not None else T("limite atteinte"),
                            res.model_flow, gap_limit))

    # (4) collapse after the peak: the extruder skips or grinds
    peak_i = int(np.argmax(fmean))
    peak = float(fmean[peak_i])
    for i in range(peak_i + 1, len(valid)):
        if peak > 0 and fmean[i] < peak * (1.0 - collapse_frac):
            res.collapse_flow = float(q[i])
            break

    soft = [(v, k) for k, v in (("deviation", res.deviation_flow),
                                ("variance", res.variance_onset_flow),
                                ("heater", res.heater_flow),
                                ("model", res.model_flow)) if v is not None]
    if soft:
        res.limit_flow, src = min(soft)
        res.limit_source = T(MARKER_LABELS[src])
    elif res.collapse_flow is not None:
        res.limit_flow = res.collapse_flow
        res.limit_source = T(MARKER_LABELS["collapse"])
        notes.append(T("aucun signe avant l'effondrement : limite prise à l'effondrement"))
    # (5) the first signs, gentler thresholds: the outer walls' limit
    early = []
    if res.fit is not None:
        prev = False
        for i in range(res.fit.n_points, len(valid)):
            pred = float(res.fit.eval(q[i]))
            band = max(EARLY_SIGMA * res.fit.residual_std, EARLY_REL_TOL * abs(pred))
            exceed = (fmean[i] - pred) > band
            if exceed and prev:
                early.append(float(q[i - 1]))
                break
            prev = exceed
    q_quiet = fstd[:n_fit]
    q_quiet = q_quiet[q_quiet > 0]
    if q_quiet.size:
        thr2 = EARLY_VAR_FACTOR * float(np.median(q_quiet))
        for i in range(n_fit, len(valid)):
            if fstd[i] > thr2:
                early.append(float(q[i]))
                break
    if have_heater:
        tgt2 = float(np.median(heater_target)) if heater_target is not None and len(heater_target) else None
        if tgt2 is not None:
            for lv in valid:
                if lv.temp_mean is not None and lv.temp_mean < tgt2 - EARLY_TEMP_DROP:
                    early.append(float(lv.flow))
                    break
    if res.limit_flow is not None:
        early.append(res.limit_flow)
    if early:
        res.early_flow = min(early)
        res.recommended_external = round(res.early_flow * (1.0 - derate), 1)

    if res.limit_flow is not None:
        res.recommended_max_flow = round(res.limit_flow * (1.0 - derate), 1)
    else:
        res.above_range = True
        res.recommended_max_flow = float(q[-1])
        notes.append(T("aucune limite atteinte : le débit max est au-dessus de %.1f mm³/s, "
                     "relance avec un MAX plus haut") % q[-1])
    return res
