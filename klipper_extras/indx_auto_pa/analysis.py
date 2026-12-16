# INDX auto PA - analysis of an in-air pressure advance sweep
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# The estimators below are ported from CNCKitchen/PrusaPATuner
# (src/prusa_pa_tuner/analysis.py, AGPL-3.0-or-later):
#   - phase lag by cross-correlation, quadratic fit, descending zero crossing
#   - Snapmaker U1 style integral area around each velocity transition
#   - bd_pressure style step response metrics per low-high-low cycle,
#     composite cost (default weights), signed rise / fall area zero
#     crossings (local Theil-Sen fit), per-segment K estimate
# The formulas, thresholds and quality gates are kept as in PrusaPATuner so
# the two can be compared by eye. What differs here:
#   - no SciPy: linear detrend and the cross-correlation use NumPy only
#     (FFT based), so nothing has to be installed in Kalico's klippy-env;
#   - no cycle detection: Klipper gives the exact print time of every
#     slow->fast and fast->slow transition (toolhead lookahead callbacks), so
#     PrusaPATuner's anchor / pos_x / force-edge detection layer is not needed;
#   - the force is oriented first (extrusion must read as a positive force),
#     because the INDX load cell reads extrusion as a force drop;
#   - one recommended K, the median of the estimators that worked (see
#     recommend()), with all of them reported side by side;
#   - one more estimator, from the Klipper load cell PA work (Klipper
#     Discourse, "Automatic PA calibration using hotend loadcells"): after
#     each speed step the force follows A + B*exp(-t/tau) + D*t, and tau is
#     the nozzle's time constant, i.e. the pressure advance K. The pressure
#     advance in force during the sweep only changes B, not tau, so every
#     cycle of every K gives a tau; their median, with a 90 % confidence
#     interval, is the "exp" estimate.
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from .i18n import T

_trapz = getattr(np, "trapezoid", None) or getattr(np, "trapz")

# ---------------------------------------------------------------------------
# Constants (PrusaPATuner values)
# ---------------------------------------------------------------------------
RESAMPLE_HZ = 1000.0
MIN_COVERAGE_FOR_FIT = 0.5
MAX_DROPOUT_FRAC = 0.05
MIN_INCLUDED_SEGS = 4

BD_METRIC_NAMES = (
    "baseline_median",
    "baseline_noise_std",
    "rise_delay",
    "rise_error_area",
    "rise_signed_area",
    "rise_slope",
    "overshoot",
    "high_level",
    "plateau_slope",
    "plateau_creep",
    "fall_delay",
    "fall_error_area",
    "fall_signed_area",
    "undershoot",
    "tail_area",
    "settling_time",
    "k_estimate",
)

BD_DEFAULT_WEIGHTS = {
    "rise_error_area": 1.0,
    "overshoot": 2.0,
    "undershoot": 2.0,
    "tail_area": 1.0,
    "plateau_slope": 0.5,
    "rise_delay": 1.0,
    "fall_delay": 1.0,
    "settling_time": 0.5,
}

ESTIMATORS = ("bd", "fall", "segments", "integral", "phase", "exp")
# French; T() at use, in the language of the moment
ESTIMATOR_LABELS = {
    "bd": "bd_pressure (coût composite)",
    "fall": "aire signée de descente (passage à zéro)",
    "segments": "estimation par segment (aire / amplitude)",
    "integral": "aire intégrale U1 (passage à zéro)",
    "phase": "déphasage (passage à zéro)",
    "exp": "réponse exponentielle (constante de temps)",
}
# exponential step response: tau search range (s), quality gates
EXP_TAU_MIN = 0.002
EXP_TAU_MAX = 0.4
EXP_MIN_R2 = 0.6
EXP_MIN_AMPL = 0.15         # |B| / force step
EXP_FALL_WINDOW = 0.6       # s of the slow leg fitted after a fast -> slow step


# ---------------------------------------------------------------------------
# Data classes (plain dataclasses: Python 3.9 compatible)
# ---------------------------------------------------------------------------
@dataclass
class FitResult:
    k_opt: float
    slope: float
    intercept: float
    r_squared: float
    method: str
    quad: float = 0.0


@dataclass
class KPlan:
    """One K of the sweep, as the Kalico module ran it. Times are in the
    same clock as the samples (sweep relative seconds)."""
    k: float
    t_start: float           # start of the lead slow leg
    t_end: float             # end of the last slow leg
    rising: list             # slow->fast transition times, one per cycle
    falling: list            # fast->slow transition times, one per cycle


@dataclass
class KResult:
    k: float
    n_samples: int
    phase_lag_ms: float
    integral_area: float
    integral_area_legacy: float
    force_mean: float
    force_std: float
    coverage: float = 1.0
    dropouts: int = 0
    integral_n_included: int = 0
    integral_n_total: int = 0


@dataclass
class BdSegment:
    k: float
    seg_idx: int
    t_start: float
    t_rise: float
    t_fall: float
    t_end: float
    t_rise_end: float | None = None
    t_fall_start: float | None = None
    t_fall_end: float | None = None
    t_peak: float | None = None
    t_trough: float | None = None
    n_samples: int = 0
    metrics: dict = field(default_factory=dict)
    excluded: bool = False
    exclusion_reasons: list = field(default_factory=list)


@dataclass
class BdKResult:
    k: float
    n_segments_total: int
    n_segments_included: int
    medians: dict = field(default_factory=dict)
    normalised: dict = field(default_factory=dict)
    mads: dict = field(default_factory=dict)
    iqrs: dict = field(default_factory=dict)


@dataclass
class SweepResult:
    per_k: list
    bd_per_k: list
    bd_segments: list
    sample_rate_hz: float
    force_sign: float
    force_delta: float           # fast plateau minus slow plateau (g)
    noise_std: float             # slow plateau noise (g)
    phase_fit: FitResult | None = None
    integral_fit: FitResult | None = None
    integral_legacy_fit: FitResult | None = None
    bd_k_opt: float | None = None
    bd_cost: list = field(default_factory=list)
    bd_signed_rise_fit: FitResult | None = None
    bd_signed_fall_fit: FitResult | None = None
    bd_k_from_segments: float | None = None
    bd_k_from_segments_mad: float | None = None
    bd_k_from_segments_n: int = 0
    estimates: dict = field(default_factory=dict)
    exp_k: float | None = None
    exp_ci: list | None = None      # [low, high], 90 %
    exp_n: int = 0
    exp_per_k: list = field(default_factory=list)   # median tau per K (or nan)
    k_opt: float | None = None
    k_opt_source: str = ""
    k_spread: float | None = None
    k_measured: float | None = None  # before the calibration on known K
    notes: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# Signal helpers
# ---------------------------------------------------------------------------
def resample_uniform(t, y, dt):
    """Linear-interpolate (t, y) onto a uniform grid with spacing dt."""
    if len(t) < 2:
        return np.array([]), np.array([])
    t0 = t[0]
    t1 = t[-1]
    n = max(2, int(np.floor((t1 - t0) / dt)) + 1)
    grid = t0 + np.arange(n) * dt
    return grid, np.interp(grid, t, y)


def detrend(y):
    """Remove the least-squares line (scipy.signal.detrend type='linear')."""
    y = np.asarray(y, dtype=float)
    if len(y) < 4:
        return y - np.mean(y) if len(y) else y
    x = np.arange(len(y), dtype=float)
    slope, intercept = np.polyfit(x, y, 1)
    return y - (slope * x + intercept)


def _correlate_full(f, c):
    """Full linear cross-correlation, same as scipy.signal.correlate(f, c,
    'full'): out[i] = sum_n f[n + lag] * c[n], lags from -(len(c)-1) to
    len(f)-1. FFT based (the direct sum is far too slow on a Pi)."""
    n_f, n_c = len(f), len(c)
    n = n_f + n_c - 1
    nfft = 1 << (n - 1).bit_length()
    r = np.fft.irfft(np.fft.rfft(f, nfft) * np.conj(np.fft.rfft(c, nfft)), nfft)
    corr = np.concatenate((r[nfft - (n_c - 1):], r[:n_f])) if n_c > 1 else r[:n_f]
    lags = np.arange(-(n_c - 1), n_f)
    return corr, lags


def parabolic_peak(corr, lags):
    if len(corr) < 3:
        return 0.0
    i = int(np.argmax(corr))
    if i == 0 or i == len(corr) - 1:
        return float(lags[i])
    y0, y1, y2 = corr[i - 1], corr[i], corr[i + 1]
    denom = y0 - 2.0 * y1 + y2
    if denom == 0:
        return float(lags[i])
    delta = 0.5 * (y0 - y2) / denom
    return float(lags[i] + delta * (lags[1] - lags[0]))


def phase_lag_ms(force, command, dt, max_lag_s=1.0):
    """Cross-correlate force vs command, peak lag in ms (NaN on a boundary
    hit: aliased or noise)."""
    if len(force) < 8 or len(command) < 8:
        return float("nan")
    f = detrend(force)
    c = detrend(command)
    f = f / (np.std(f) + 1e-12)
    c = c / (np.std(c) + 1e-12)
    corr, lags_idx = _correlate_full(f, c)
    lags_s = lags_idx * dt
    mask = np.abs(lags_s) <= max_lag_s
    if not mask.any():
        return float("nan")
    masked_corr = corr[mask]
    masked_lags = lags_s[mask]
    peak_i = int(np.argmax(masked_corr))
    if peak_i == 0 or peak_i == len(masked_corr) - 1:
        return float("nan")
    return parabolic_peak(masked_corr, masked_lags) * 1000.0


def integral_area_legacy(force, command):
    if len(force) < 4 or len(command) < 4:
        return float("nan")
    f = force - np.mean(force)
    dc = np.diff(command, prepend=command[0])
    return float(np.sum(f * np.sign(dc)))


def integral_area_from_segments(t_rel, force_y, segments, half_win_s):
    """U1 style integral over the INCLUDED bd segments only, so both
    analyses share one exclusion gate. Returns (area, n_included, n_total)."""
    n_tot = len(segments)
    if half_win_s <= 0 or n_tot == 0:
        return float("nan"), 0, n_tot
    t_arr = np.asarray(t_rel, dtype=float)
    y_arr = np.asarray(force_y, dtype=float)
    total = 0.0
    n_inc = 0
    for seg in segments:
        if seg.excluded:
            continue
        t_r = float(seg.t_rise)
        t_f = float(seg.t_fall)
        if not np.isfinite(t_r) or not np.isfinite(t_f) or t_f <= t_r:
            continue
        m_pair = (t_arr >= t_r - half_win_s) & (t_arr <= t_f + half_win_s)
        m_sf = (t_arr >= t_r - half_win_s) & (t_arr <= t_r + half_win_s)
        m_fs = (t_arr >= t_f - half_win_s) & (t_arr <= t_f + half_win_s)
        if int(m_pair.sum()) < 4 or int(m_sf.sum()) < 2 or int(m_fs.sum()) < 2:
            continue
        local_mean = float(np.mean(y_arr[m_pair]))
        a_sf = float(_trapz(y_arr[m_sf] - local_mean, t_arr[m_sf]))
        a_fs = float(_trapz(y_arr[m_fs] - local_mean, t_arr[m_fs]))
        total += a_sf - a_fs
        n_inc += 1
    if n_inc == 0:
        return float("nan"), 0, n_tot
    return float(total), n_inc, n_tot


def square_wave(t_grid, rising, falling, low_val, high_val):
    """high_val between each (rising, falling) pair, low_val elsewhere."""
    out = np.full(len(t_grid), low_val, dtype=float)
    for r, f in zip(rising, falling):
        out[(t_grid >= r) & (t_grid < f)] = high_val
    return out


def smoothed_step(t, t_edge, half_smooth):
    """0 -> 1 step at t_edge, smoothed the way Klipper smooths pressure
    advance: a triangular window of total width smooth_time (= 2 x
    half_smooth) centred on the edge, so the step is an S-curve from
    t_edge - half_smooth to t_edge + half_smooth."""
    t = np.asarray(t, dtype=float)
    if half_smooth <= 0:
        return (t >= t_edge).astype(float)
    u = np.clip((t - t_edge) / half_smooth, -1.0, 1.0)
    return np.where(u < 0, 0.5 * (1.0 + u) ** 2, 1.0 - 0.5 * (1.0 - u) ** 2)


def detect_dropouts(seg_t, seg_y):
    """PrusaPATuner's strict dropout test: a time gap > max(10 x median dt,
    50 ms) AND a force jump > half the window's P10-P90 spread."""
    if len(seg_t) < 10:
        return []
    seg_t = np.asarray(seg_t, dtype=float)
    seg_y = np.asarray(seg_y, dtype=float)
    dt_intervals = np.diff(seg_t)
    median_dt = float(np.median(dt_intervals))
    time_gap_mask = dt_intervals > max(10.0 * median_dt, 0.050)
    spread = float(np.percentile(seg_y, 90) - np.percentile(seg_y, 10))
    if spread <= 50.0:
        return []
    jumps = np.abs(np.diff(seg_y)) > 0.5 * spread
    idx = np.where(time_gap_mask & jumps)[0] + 1
    return [float(seg_t[i]) for i in idx]


# ---------------------------------------------------------------------------
# bd_pressure segment metrics (PrusaPATuner _bd_segment_metrics)
# ---------------------------------------------------------------------------
def _nan_metrics():
    return {name: float("nan") for name in BD_METRIC_NAMES}


def bd_segment_metrics(force_t, force_y, k, seg_idx, t_start, t_rise, t_fall,
                       t_end, slow_half_s, fast_half_s, dropout_t,
                       smooth_time=0.0):
    """The region metrics of one low-high-low cycle, measured on the force
    tared to the cycle's own low baseline. See PrusaPATuner for the region
    map (R1 baseline .. R8 recovery tail)."""
    metrics = _nan_metrics()
    excluded = False
    reasons = []

    def _seg(**kw):
        return BdSegment(k=k, seg_idx=seg_idx, t_start=t_start, t_rise=t_rise,
                         t_fall=t_fall, t_end=t_end, metrics=metrics,
                         excluded=excluded, exclusion_reasons=reasons, **kw)

    mask = (force_t >= t_start) & (force_t <= t_end)
    t = force_t[mask]
    y = force_y[mask]
    n = int(len(t))
    if n < 20:
        excluded = True
        reasons.append("only %d samples in segment window" % n)
        return _seg(n_samples=n)

    if len(dropout_t):
        in_seg = (dropout_t >= t_start) & (dropout_t <= t_end)
        if in_seg.any():
            crit_lo = t_rise - 0.1 * slow_half_s
            crit_hi = t_fall + 0.5 * slow_half_s
            crit_mask = in_seg & (dropout_t >= crit_lo) & (dropout_t <= crit_hi)
            if crit_mask.any():
                reasons.append("dropout at t=%.2fs (segment-rel) in critical "
                               "region" % (float(dropout_t[crit_mask][0]) - t_start))
                excluded = True

    seg_rate_hz = n / max(t_end - t_start, 1e-9)
    if seg_rate_hz < 40.0:
        reasons.append("low sample rate %.0fHz (expected >= 40Hz)" % seg_rate_hz)
        excluded = True

    r1_mask = (t >= t_start + 0.15 * slow_half_s) & (t <= t_rise - 0.05 * slow_half_s)
    if int(r1_mask.sum()) < 4:
        reasons.append("baseline window too narrow")
        excluded = True
        return _seg(n_samples=n)
    baseline_y = y[r1_mask]
    baseline_median = float(np.median(baseline_y))
    baseline_noise_std = float(np.std(baseline_y))
    metrics["baseline_median"] = baseline_median
    metrics["baseline_noise_std"] = baseline_noise_std
    y_tared = y - baseline_median

    coarse_mask = (t >= t_rise + 0.5 * fast_half_s) & (t <= t_fall - 0.05 * fast_half_s)
    coarse_high_tared = (float(np.median(y_tared[coarse_mask]))
                         if int(coarse_mask.sum()) >= 3 else float("nan"))

    RISE_COMPLETION_FRAC = 0.90
    FALL_COMPLETION_FRAC = 0.10
    FALL_SUSTAIN_S = 0.05
    t_rise_end = None
    t_fall_start = None
    t_fall_end = None
    if np.isfinite(coarse_high_tared) and coarse_high_tared > 0:
        rise_thr = RISE_COMPLETION_FRAC * coarse_high_tared
        fall_thr = FALL_COMPLETION_FRAC * coarse_high_tared
        for idx in np.where((t >= t_rise) & (t <= t_rise + 0.5 * fast_half_s))[0]:
            if y_tared[idx] >= rise_thr:
                t_rise_end = float(t[idx])
                break
        lo = max(t_rise_end + 0.05 if t_rise_end is not None
                 else t_rise + 0.3 * fast_half_s,
                 t_fall - 0.3 * fast_half_s)
        hi = t_fall + 0.1 * fast_half_s
        for idx in np.where((t >= lo) & (t <= hi))[0]:
            if y_tared[idx] >= rise_thr:
                continue
            future = y_tared[(t > t[idx]) & (t <= float(t[idx]) + FALL_SUSTAIN_S)]
            if len(future) == 0 or not np.any(future >= rise_thr):
                t_fall_start = float(t[idx])
                break
        anchor = t_fall_start if t_fall_start is not None else t_fall
        for idx in np.where((t >= anchor) & (t <= anchor + 0.5 * slow_half_s))[0]:
            if y_tared[idx] <= fall_thr:
                t_fall_end = float(t[idx])
                break

    peak_hi = ((t_rise_end + 0.10 * fast_half_s) if t_rise_end is not None
               else (t_rise + 0.20 * fast_half_s))
    peak_mask = (t >= t_rise) & (t <= peak_hi)
    t_peak = None
    peak_idx = None
    if int(peak_mask.sum()) >= 2:
        local = np.where(peak_mask)[0]
        peak_idx = int(local[int(np.argmax(y_tared[local]))])
        t_peak = float(t[peak_idx])

    settle_margin = max(0.030, 0.10 * fast_half_s)
    pre_fall_margin = max(0.020, 0.10 * fast_half_s)
    if t_rise_end is not None:
        plateau_lo = t_rise_end + settle_margin
    elif t_peak is not None:
        plateau_lo = max(t_peak, t_rise) + settle_margin
    else:
        plateau_lo = t_rise + 0.5 * fast_half_s
    plateau_hi = (t_fall_start if t_fall_start is not None else t_fall) - pre_fall_margin
    plateau_mask = (t >= plateau_lo) & (t <= plateau_hi)
    n_plat = int(plateau_mask.sum())
    high_level_tared = float("nan")
    if n_plat >= 3:
        high_level_tared = float(np.median(y_tared[plateau_mask]))
        metrics["high_level"] = high_level_tared + baseline_median
        pt = t[plateau_mask]
        py = y_tared[plateau_mask]
        if n_plat >= 4 and (pt[-1] - pt[0]) > 1e-6:
            slope, _ = np.polyfit(pt, py, 1)
            metrics["plateau_slope"] = float(slope)
            metrics["plateau_creep"] = float(abs(slope) * (pt[-1] - pt[0]))

    if t_peak is not None and np.isfinite(high_level_tared):
        peak_value = float(y_tared[peak_idx])
        plateau_noise_std = baseline_noise_std
        if n_plat >= 6:
            plateau_noise_std = float(np.std(y_tared[plateau_mask] - high_level_tared))
        sigma = max(plateau_noise_std, baseline_noise_std)
        n_win = max(2, int(peak_mask.sum()))
        metrics["overshoot"] = (peak_value - high_level_tared
                                - sigma * math.sqrt(2.0 * math.log(n_win)))

    if t_peak is not None:
        metrics["rise_delay"] = max(0.0, float(t_peak) - t_rise)
        metrics["rise_slope"] = float(y_tared[peak_idx]) / max(float(t_peak) - t_rise, 1e-9)
    if np.isfinite(high_level_tared):
        rw_mask = (t >= t_rise) & (t <= (t_fall_start if t_fall_start is not None else t_fall))
        if int(rw_mask.sum()) >= 2:
            rw_t = t[rw_mask]
            rw_y = y_tared[rw_mask]
            metrics["rise_error_area"] = float(_trapz(np.abs(high_level_tared - rw_y), rw_t))
        # Signed area against the IDEAL response, the commanded step smoothed
        # like Klipper smooths pressure advance (PrusaPATuner compares with a
        # sharp step: right on Prusa firmware, but under Klipper the smoothed
        # extruder already moves half a smooth_time before the commanded
        # edge, which biased the zero crossing by about smooth_time / 2).
        # For a first-order nozzle, area = amplitude x (K_set - K_true):
        # positive = overshoot = over-PA.
        hst = 0.5 * smooth_time
        rs_mask = (t >= t_rise - hst) & (t <= t_fall - hst)
        if int(rs_mask.sum()) >= 2:
            rs_t = t[rs_mask]
            ideal = high_level_tared * smoothed_step(rs_t, t_rise, hst)
            metrics["rise_signed_area"] = float(_trapz(y_tared[rs_mask] - ideal, rs_t))

    trough_lo = t_fall_start if t_fall_start is not None else t_fall
    trough_hi = ((t_fall_end + 0.30 * slow_half_s) if t_fall_end is not None
                 else (t_fall + 0.5 * slow_half_s))
    trough_mask = (t >= trough_lo) & (t <= trough_hi)
    t_trough = None
    trough_idx = None
    if int(trough_mask.sum()) >= 2:
        local = np.where(trough_mask)[0]
        trough_idx = int(local[int(np.argmin(y_tared[local]))])
        t_trough = float(t[trough_idx])

    fall_anchor = t_fall_start if t_fall_start is not None else t_fall
    if t_trough is not None:
        metrics["fall_delay"] = max(0.0, float(t_trough) - fall_anchor)
    fw_mask = (t >= fall_anchor) & (t <= t_end)
    if int(fw_mask.sum()) >= 2:
        fw_t = t[fw_mask]
        fw_y = y_tared[fw_mask]
        metrics["fall_error_area"] = float(_trapz(np.abs(fw_y), fw_t))
    # Signed fall area against the smoothed ideal (see the rise above):
    # area = amplitude x (K_true - K_set), positive = drool tail = under-PA.
    # So every cycle estimates K_true = K_set + area / amplitude.
    if np.isfinite(high_level_tared) and high_level_tared > 0:
        hst = 0.5 * smooth_time
        fs_mask = (t >= t_fall - hst) & (t <= t_end)
        if int(fs_mask.sum()) >= 2:
            fs_t = t[fs_mask]
            ideal = high_level_tared * (1.0 - smoothed_step(fs_t, t_fall, hst))
            metrics["fall_signed_area"] = float(_trapz(y_tared[fs_mask] - ideal, fs_t))
            metrics["k_estimate"] = k + metrics["fall_signed_area"] / high_level_tared

    if t_trough is not None:
        trough_value = float(y_tared[trough_idx])
        n_win = max(2, int(trough_mask.sum()))
        metrics["undershoot"] = (-trough_value
                                 - baseline_noise_std * math.sqrt(2.0 * math.log(n_win)))

    recov_margin = max(0.030, 0.05 * slow_half_s)
    if t_fall_end is not None:
        recov_lo = t_fall_end + recov_margin
    elif t_trough is not None:
        recov_lo = float(t_trough) + 0.10 * slow_half_s
    else:
        recov_lo = float("inf")
    if np.isfinite(recov_lo):
        recov_mask = (t >= recov_lo) & (t <= t_end - 0.05 * slow_half_s)
        if int(recov_mask.sum()) >= 2:
            metrics["tail_area"] = float(_trapz(np.abs(y_tared[recov_mask]), t[recov_mask]))
            tol = max(3.0 * baseline_noise_std, 1e-9)
            settle_t = float("nan")
            settle_anchor = (float(t_trough) if t_trough is not None
                             else (t_fall_end if t_fall_end is not None else t_fall))
            post = (t >= settle_anchor) & (t <= t_end)
            pt = t[post]
            ok = np.abs(y_tared[post]) < tol
            start_idx = None
            for i in range(len(pt)):
                if not ok[i]:
                    start_idx = None
                    continue
                if start_idx is None:
                    start_idx = i
                if pt[i] - pt[start_idx] >= 0.10:
                    settle_t = float(pt[start_idx]) - t_fall
                    break
            metrics["settling_time"] = settle_t

    if np.isfinite(high_level_tared) and baseline_noise_std > 0:
        leg_delta = high_level_tared
        if leg_delta < 3.0 * baseline_noise_std:
            reasons.append("rise %.1f below 3*noise %.1f" % (leg_delta, 3 * baseline_noise_std))
            excluded = True
        if leg_delta > 0 and baseline_noise_std > 0.30 * leg_delta:
            reasons.append("baseline noise %.1f > 30%% of leg delta %.1f"
                           % (baseline_noise_std, leg_delta))
            excluded = True
    if t_trough is not None and baseline_noise_std > 0:
        trough_value = float(y_tared[trough_idx])
        if (np.isfinite(high_level_tared)
                and high_level_tared > 3.0 * baseline_noise_std
                and abs(trough_value) > 5.0 * high_level_tared):
            reasons.append("fall to %.1f more than 5x leg delta - likely noise spike"
                           % trough_value)
            excluded = True

    return _seg(t_rise_end=t_rise_end, t_fall_start=t_fall_start,
                t_fall_end=t_fall_end, t_peak=t_peak, t_trough=t_trough,
                n_samples=n)


def bd_aggregate_per_k(segments_by_k):
    out = []
    for k, segs in segments_by_k:
        included = [s for s in segs if not s.excluded]
        medians, mads, iqrs = {}, {}, {}
        for name in BD_METRIC_NAMES:
            arr = np.asarray([s.metrics.get(name, float("nan")) for s in included],
                             dtype=float)
            if not len(arr) or np.isnan(arr).all():
                medians[name] = mads[name] = iqrs[name] = float("nan")
                continue
            med = float(np.nanmedian(arr))
            medians[name] = med
            finite = arr[np.isfinite(arr)]
            if len(finite) >= 2:
                mads[name] = float(1.4826 * np.median(np.abs(finite - med)))
                q75, q25 = np.percentile(finite, [75, 25])
                iqrs[name] = float(q75 - q25)
            else:
                mads[name] = iqrs[name] = float("nan")
        out.append(BdKResult(k=float(k), n_segments_total=len(segs),
                             n_segments_included=len(included), medians=medians,
                             mads=mads, iqrs=iqrs))
    return out


def bd_compute_normalised(per_k):
    """Divide each metric by a robust sweep-wide scale (p90 of |medians|,
    or the max when the metric is ~0 almost everywhere)."""
    for name in BD_METRIC_NAMES:
        vals = np.asarray([r.medians.get(name, float("nan")) for r in per_k], dtype=float)
        finite_abs = np.abs(vals[np.isfinite(vals)])
        if len(finite_abs) == 0:
            denom = 0.0
        else:
            p90 = float(np.percentile(finite_abs, 90))
            mx = float(finite_abs.max())
            denom = p90 if p90 > 0.05 * mx else mx
        for r, v in zip(per_k, vals):
            r.normalised[name] = (float(v / denom) if denom > 0 and np.isfinite(v)
                                  else float("nan"))


def bd_compute_cost(per_k, weights):
    cost = np.zeros(len(per_k), dtype=float)
    for i, r in enumerate(per_k):
        total = 0.0
        any_nan = False
        for name, w in weights.items():
            v = r.normalised.get(name, float("nan"))
            if not np.isfinite(v):
                any_nan = True
                break
            if name in ("overshoot", "undershoot"):
                v = max(0.0, v)
            total += w * v
        cost[i] = float("nan") if any_nan else total
    return cost


def argmin_with_parabolic(k_values, cost):
    if len(k_values) == 0 or len(cost) == 0:
        return None
    finite = np.isfinite(cost)
    if not finite.any():
        return None
    k_f = np.asarray(k_values, dtype=float)[finite]
    c_f = np.asarray(cost, dtype=float)[finite]
    i = int(np.argmin(c_f))
    if len(c_f) < 3 or i == 0 or i == len(c_f) - 1:
        return float(k_f[i])
    x0, x1, x2 = float(k_f[i - 1]), float(k_f[i]), float(k_f[i + 1])
    y0, y1, y2 = float(c_f[i - 1]), float(c_f[i]), float(c_f[i + 1])
    denom = (x0 - x1) * (x0 - x2) * (x1 - x2)
    if denom == 0:
        return x1
    a = (x2 * (y1 - y0) + x1 * (y0 - y2) + x0 * (y2 - y1)) / denom
    b = (x2 * x2 * (y0 - y1) + x1 * x1 * (y2 - y0) + x0 * x0 * (y1 - y2)) / denom
    if a <= 0:
        return x1
    return float(max(min(-b / (2.0 * a), x2), x0))


def linear_fit_zero_crossing(k_values, y_values, method):
    y_values = np.asarray(y_values, dtype=float)
    mask = np.isfinite(y_values)
    if mask.sum() < 2:
        return None
    k = np.asarray(k_values, dtype=float)[mask]
    y = y_values[mask]
    if np.allclose(np.std(k), 0):
        return None
    slope, intercept = np.polyfit(k, y, 1)
    if slope == 0:
        return None
    y_pred = slope * k + intercept
    ss_res = float(np.sum((y - y_pred) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return FitResult(k_opt=float(-intercept / slope), slope=float(slope),
                     intercept=float(intercept), r_squared=r2, method=method)


def quadratic_zero_crossing(k_values, y_values, method):
    """Quadratic fit, DESCENDING zero crossing inside the sweep (+-20%);
    the global linear fit otherwise (PrusaPATuner, phase lag)."""
    y_values = np.asarray(y_values, dtype=float)
    mask = np.isfinite(y_values)
    if mask.sum() < 4:
        return linear_fit_zero_crossing(k_values, y_values, method)
    k = np.asarray(k_values, dtype=float)[mask]
    y = y_values[mask]
    if len(np.unique(k)) < 3:
        return linear_fit_zero_crossing(k_values, y_values, method)
    a, b, c = np.polyfit(k, y, 2)
    if a == 0.0:
        return linear_fit_zero_crossing(k_values, y_values, method)
    disc = b * b - 4.0 * a * c
    if disc < 0:
        return linear_fit_zero_crossing(k_values, y_values, method)
    sq = math.sqrt(disc)
    roots = ((-b - sq) / (2.0 * a), (-b + sq) / (2.0 * a))
    margin = 0.2 * (k.max() - k.min())
    lo, hi = k.min() - margin, k.max() + margin
    descending = [r for r in roots if lo <= r <= hi and (2.0 * a * r + b) < 0]
    if not descending:
        return linear_fit_zero_crossing(k_values, y_values, method)
    y_pred = a * k * k + b * k + c
    ss_res = float(np.sum((y - y_pred) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return FitResult(k_opt=float(descending[0]), slope=float(b), intercept=float(c),
                     r_squared=r2, method=method + "_quad", quad=float(a))


def signed_area_zero_crossing_fit(k_values, y_values, method, half_window=5):
    """(+ -> -) sign change of the per-K signed area, local Theil-Sen line
    over +-half_window K values around it (Snapmaker U1 fits 4-5 points)."""
    y_values = np.asarray(y_values, dtype=float)
    mask = np.isfinite(y_values)
    if mask.sum() < 3:
        return linear_fit_zero_crossing(k_values, y_values, method)
    k = np.asarray(k_values, dtype=float)[mask]
    y = y_values[mask]
    flips = [i for i in range(len(y) - 1) if y[i] > 0 >= y[i + 1]]
    if not flips:
        return linear_fit_zero_crossing(k_values, y_values, method)
    mid_flip_k = float(np.median([k[i] for i in flips]))
    cross = min(flips, key=lambda i: abs(k[i] - mid_flip_k))
    lo = max(0, cross - half_window + 1)
    hi = min(len(y), cross + 1 + half_window)
    kw = k[lo:hi]
    yw = y[lo:hi]
    if len(kw) < 3:
        return linear_fit_zero_crossing(k_values, y_values, method)
    slopes = [(yw[j] - yw[i]) / (kw[j] - kw[i])
              for i in range(len(kw)) for j in range(i + 1, len(kw)) if kw[j] != kw[i]]
    if not slopes:
        return linear_fit_zero_crossing(k_values, y_values, method)
    slope = float(np.median(slopes))
    if slope == 0:
        return linear_fit_zero_crossing(k_values, y_values, method)
    intercept = float(np.median(yw - slope * kw))
    k_opt = float(min(max(-intercept / slope, kw[0]), kw[-1]))
    y_pred = slope * kw + intercept
    ss_res = float(np.sum((yw - y_pred) ** 2))
    ss_tot = float(np.sum((yw - np.mean(yw)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return FitResult(k_opt=k_opt, slope=slope, intercept=intercept, r_squared=r2,
                     method=method + "_theil_sen_local")


# ---------------------------------------------------------------------------
# Exponential step response
# ---------------------------------------------------------------------------
def fit_exp_step(t, y, tau_min=EXP_TAU_MIN, tau_max=EXP_TAU_MAX):
    """Least squares y = A + B*exp(-t/tau) + D*t, t from the window start.
    For a fixed tau the model is linear in A, B, D: tau is searched on a
    log grid, then refined by a parabola through the best three. Returns
    (tau, B, r2) or None."""
    t = np.asarray(t, dtype=float)
    y = np.asarray(y, dtype=float)
    if len(t) < 12:
        return None
    t = t - t[0]
    span = float(t[-1])
    if span <= 0:
        return None
    hi = min(tau_max, 2.0 * span)
    if hi <= tau_min:
        return None
    taus = np.geomspace(tau_min, hi, 40)
    ones = np.ones_like(t)
    sse = np.empty(len(taus))
    coefs = []
    for i, tau in enumerate(taus):
        x = np.column_stack((ones, np.exp(-t / tau), t))
        c, _, _, _ = np.linalg.lstsq(x, y, rcond=None)
        sse[i] = float(np.sum((x @ c - y) ** 2))
        coefs.append(c)
    i = int(np.argmin(sse))
    if i == 0 or i == len(taus) - 1:
        return None                     # at a bound: no time constant inside
    lt = np.log(taus[i - 1:i + 2])
    y3 = sse[i - 1:i + 2]
    denom = (lt[0] - lt[1]) * (lt[0] - lt[2]) * (lt[1] - lt[2])
    tau = float(taus[i])
    if denom != 0:
        a = (lt[2] * (y3[1] - y3[0]) + lt[1] * (y3[0] - y3[2]) + lt[0] * (y3[2] - y3[1])) / denom
        b = (lt[2] ** 2 * (y3[0] - y3[1]) + lt[1] ** 2 * (y3[2] - y3[0]) + lt[0] ** 2 * (y3[1] - y3[2])) / denom
        if a > 0:
            tau = float(np.exp(min(max(-b / (2 * a), lt[0]), lt[2])))
    x = np.column_stack((ones, np.exp(-t / tau), t))
    c, _, _, _ = np.linalg.lstsq(x, y, rcond=None)
    pred = x @ c
    ss_res = float(np.sum((y - pred) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return tau, float(c[1]), r2


def exp_estimate(t, force, plans, smooth_time, slow_half_s, fast_half_s, step,
                 drop_first_cycle=True):
    """tau of every rise (slow -> fast) and fall (fast -> slow) of the sweep;
    force oriented. Returns (taus, per_k_median). The window starts half a
    smooth_time after the step: the smoothed command is flat from there."""
    start = 0.5 * float(smooth_time) + 0.002
    taus, per_k = [], []
    for p in plans:
        mine = []
        for i, (r, f) in enumerate(zip(p.rising, p.falling)):
            if drop_first_cycle and i == 0 and len(p.rising) >= 3:
                continue
            for a, b in ((r + start, f), (f + start, f + min(slow_half_s, EXP_FALL_WINDOW))):
                m = (t >= a) & (t < b)
                if int(m.sum()) < 12:
                    continue
                fit = fit_exp_step(t[m], force[m])
                if fit is None:
                    continue
                tau, amp, r2 = fit
                if r2 < EXP_MIN_R2 or not (step > 0) or abs(amp) < EXP_MIN_AMPL * step:
                    continue
                mine.append(tau)
        taus.extend(mine)
        per_k.append(float(np.median(mine)) if mine else float("nan"))
    return taus, per_k


def median_ci90(values):
    """Median and its 90 % confidence interval (normal approximation of the
    median's standard error: 1.2533 sigma / sqrt(n), sigma from the MAD)."""
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if len(v) == 0:
        return None, None
    med = float(np.median(v))
    if len(v) < 3:
        return med, None
    sigma = 1.4826 * float(np.median(np.abs(v - med)))
    half = 1.645 * 1.2533 * sigma / math.sqrt(len(v))
    return med, [med - half, med + half]


# ---------------------------------------------------------------------------
# Force orientation (INDX: extrusion reads as a force DROP)
# ---------------------------------------------------------------------------
def plateau_levels(t, force, plans, slow_half_s, fast_half_s):
    """Median force over the second half of every fast leg and of every slow
    leg that follows a fast leg. Returns (slow_values, fast_values)."""
    slow_vals, fast_vals = [], []
    for p in plans:
        for r, f in zip(p.rising, p.falling):
            m_fast = (t >= r + 0.5 * fast_half_s) & (t < f)
            m_slow = (t >= f + 0.5 * slow_half_s) & (t < f + slow_half_s)
            if int(m_fast.sum()) >= 3:
                fast_vals.append(float(np.median(force[m_fast])))
            if int(m_slow.sum()) >= 3:
                slow_vals.append(float(np.median(force[m_slow])))
    return slow_vals, fast_vals


def orient_force(t, force, plans, slow_half_s, fast_half_s):
    """Returns (sign, delta, noise): the force times sign rises when the
    extruder speeds up; delta = fast plateau - slow plateau after the flip;
    noise = std of the slow plateaus around their median."""
    slow_vals, fast_vals = plateau_levels(t, force, plans, slow_half_s, fast_half_s)
    if len(slow_vals) < 3 or len(fast_vals) < 3:
        return 1.0, float("nan"), float("nan")
    delta = float(np.median(fast_vals) - np.median(slow_vals))
    sign = -1.0 if delta < 0 else 1.0
    noise_parts = []
    for p in plans:
        for f in p.falling:
            m = (t >= f + 0.5 * slow_half_s) & (t < f + slow_half_s)
            if int(m.sum()) >= 3:
                seg = force[m]
                noise_parts.append(float(np.std(seg)))
    noise = float(np.median(noise_parts)) if noise_parts else float("nan")
    return sign, abs(delta), noise


# ---------------------------------------------------------------------------
# Whole sweep
# ---------------------------------------------------------------------------
def analyse_sweep(t, force, plans, slow_v, fast_v, slow_half_s, fast_half_s,
                  smooth_time=0.0, sensor_delay=0.0, weights=None,
                  drop_first_cycle=True):
    """t / force: every load cell sample of the sweep (s, g), sweep relative.
    plans: list of KPlan in sweep order. slow_v / fast_v: the commanded
    extruder speeds (mm/s, only the shape matters). smooth_time: the
    extruder's pressure_advance_smooth_time during the sweep. sensor_delay:
    the load cell's own filter delay (s), taken off the sample times (every
    estimator reads K too high by about that delay). Returns a SweepResult."""
    weights = dict(BD_DEFAULT_WEIGHTS) if weights is None else weights
    t = np.asarray(t, dtype=float) - float(sensor_delay)
    force = np.asarray(force, dtype=float)
    notes = []
    order = np.argsort(t, kind="stable")
    t = t[order]
    force = force[order]

    sign, delta, noise = orient_force(t, force, plans, slow_half_s, fast_half_s)
    force = force * sign
    if sign < 0:
        notes.append(T("force inversée : sur cette cellule l'extrusion fait baisser la "
                     "mesure (normal sur l'INDX)"))
    in_rate = (len(t) - 1) / (t[-1] - t[0]) if len(t) > 1 and t[-1] > t[0] else 0.0
    dt = 1.0 / RESAMPLE_HZ

    per_k = []
    bd_segments = []
    segments_by_k = []
    lags, areas, areas_legacy, coverages = [], [], [], []
    for p in plans:
        cycle_period = slow_half_s + fast_half_s
        t_lo, t_hi = p.t_start, p.t_end
        mask = (t >= t_lo) & (t <= t_hi)
        seg_t = t[mask]
        seg_y = force[mask]
        coverage = min(1.0, len(seg_t) / max(1.0, (t_hi - t_lo) * max(in_rate, 1.0)))
        dropout_t = detect_dropouts(seg_t, seg_y)
        if len(seg_t) < 8:
            notes.append(T("K=%.4f : seulement %d échantillons, ignoré") % (p.k, len(seg_t)))
            per_k.append(KResult(k=p.k, n_samples=len(seg_t), phase_lag_ms=float("nan"),
                                 integral_area=float("nan"),
                                 integral_area_legacy=float("nan"),
                                 force_mean=float("nan"), force_std=float("nan"),
                                 coverage=coverage))
            segments_by_k.append((p.k, []))
            lags.append(float("nan"))
            areas.append(float("nan"))
            areas_legacy.append(float("nan"))
            coverages.append(coverage)
            continue
        grid, f_grid = resample_uniform(seg_t, seg_y, dt)
        command = square_wave(grid, p.rising, p.falling, slow_v, fast_v)
        lag = phase_lag_ms(f_grid, command, dt, max_lag_s=0.5 * cycle_period)
        area_legacy = integral_area_legacy(f_grid, command)

        dropout_arr = np.asarray(dropout_t, dtype=float)
        segs = []
        for i, (r, f) in enumerate(zip(p.rising, p.falling)):
            if f <= r:
                continue
            seg = bd_segment_metrics(t, force, p.k, i, r - slow_half_s, r, f,
                                     f + slow_half_s, slow_half_s, fast_half_s,
                                     dropout_arr, smooth_time=smooth_time)
            # Snapmaker U1's drop1: the first cycle after a K switch still
            # carries the previous K's pressure history.
            if drop_first_cycle and i == 0 and len(p.rising) >= 3 and not seg.excluded:
                seg.excluded = True
                seg.exclusion_reasons.append("first cycle after K switch")
            segs.append(seg)
        segments_by_k.append((p.k, segs))
        bd_segments.extend(segs)

        half_win = min(0.075, 0.5 * fast_half_s)
        area, n_inc, n_tot = integral_area_from_segments(t, force, segs, half_win)
        if n_tot > 0 and n_inc < MIN_INCLUDED_SEGS:
            area = float("nan")
        per_k.append(KResult(k=p.k, n_samples=int(len(seg_t)), phase_lag_ms=lag,
                             integral_area=area, integral_area_legacy=area_legacy,
                             force_mean=float(np.mean(seg_y)),
                             force_std=float(np.std(seg_y)), coverage=coverage,
                             dropouts=len(dropout_t), integral_n_included=int(n_inc),
                             integral_n_total=int(n_tot)))
        lags.append(lag)
        areas.append(area)
        areas_legacy.append(area_legacy)
        coverages.append(coverage)

    ks_all = np.asarray([r.k for r in per_k], dtype=float)
    cov_arr = np.asarray(coverages, dtype=float)
    drop_frac = (np.asarray([r.dropouts for r in per_k], dtype=float)
                 / np.asarray([max(1, r.n_samples) for r in per_k], dtype=float))
    quality_mask = (cov_arr >= MIN_COVERAGE_FOR_FIT) & (drop_frac <= MAX_DROPOUT_FRAC)
    if int(np.sum(~quality_mask)):
        notes.append(T("%d valeur(s) de K écartée(s) (données incomplètes)")
                     % int(np.sum(~quality_mask)))

    def _masked(arr):
        return np.asarray(arr, dtype=float)[quality_mask]

    ks_fit = ks_all[quality_mask]
    res = SweepResult(per_k=per_k, bd_per_k=[], bd_segments=bd_segments,
                      sample_rate_hz=float(in_rate), force_sign=sign,
                      force_delta=delta, noise_std=noise, notes=notes)
    res.phase_fit = quadratic_zero_crossing(ks_fit, _masked(lags), "phase_lag")
    res.integral_fit = linear_fit_zero_crossing(ks_fit, _masked(areas), "integral")
    res.integral_legacy_fit = linear_fit_zero_crossing(ks_fit, _masked(areas_legacy),
                                                       "integral_legacy")

    bd_per_k = bd_aggregate_per_k(segments_by_k)
    bd_compute_normalised(bd_per_k)
    res.bd_per_k = bd_per_k
    bd_mask = np.array([quality_mask[i] and bd_per_k[i].n_segments_included
                        >= MIN_INCLUDED_SEGS for i in range(len(bd_per_k))], dtype=bool)
    few = [r.k for i, r in enumerate(bd_per_k)
           if quality_mask[i] and r.n_segments_included < MIN_INCLUDED_SEGS]
    if few:
        notes.append(T("bd_pressure : %d K écarté(s), moins de %d cycles valides")
                     % (len(few), MIN_INCLUDED_SEGS))
    cost = bd_compute_cost(bd_per_k, weights)
    res.bd_cost = [float(c) for c in cost]
    if bd_mask.any():
        ks_bd = np.asarray([r.k for r in bd_per_k], dtype=float)[bd_mask]
        res.bd_k_opt = argmin_with_parabolic(ks_bd, cost[bd_mask])
        rise = np.asarray([r.medians.get("rise_signed_area", float("nan"))
                           for r in bd_per_k], dtype=float)[bd_mask]
        fall = np.asarray([r.medians.get("fall_signed_area", float("nan"))
                           for r in bd_per_k], dtype=float)[bd_mask]
        res.bd_signed_rise_fit = signed_area_zero_crossing_fit(ks_bd, rise,
                                                               "signed_rise_area")
        res.bd_signed_fall_fit = signed_area_zero_crossing_fit(ks_bd, fall,
                                                               "signed_fall_area")
        good_ks = set(float(k) for k in ks_bd)
        k_ests = np.asarray([s.metrics.get("k_estimate", float("nan"))
                             for s in bd_segments
                             if not s.excluded and float(s.k) in good_ks], dtype=float)
        k_ests = k_ests[np.isfinite(k_ests)]
        if len(k_ests) >= 4:
            res.bd_k_from_segments = float(np.median(k_ests))
            res.bd_k_from_segments_mad = float(
                1.4826 * np.median(np.abs(k_ests - res.bd_k_from_segments)))
            res.bd_k_from_segments_n = int(len(k_ests))
    else:
        notes.append(T("bd_pressure : aucun K n'a passé le contrôle qualité"))

    taus, res.exp_per_k = exp_estimate(t, force, plans, smooth_time, slow_half_s,
                                       fast_half_s, delta, drop_first_cycle)
    if len(taus) >= 6:
        res.exp_k, res.exp_ci = median_ci90(taus)
        res.exp_n = len(taus)
    else:
        notes.append(T("réponse exponentielle : seulement %d front(s) exploitable(s)")
                     % len(taus))

    if res.phase_fit is not None and not res.phase_fit.method.endswith("_quad"):
        notes.append(T("déphasage : pas de passage à zéro dans la plage, valeur "
                     "extrapolée (à prendre avec prudence)"))
    if in_rate < 100:
        notes.append(T("cellule de charge lue à seulement %.0f Hz : analyse bruitée")
                     % in_rate)
    recommend(res, ks_all)
    return res


def recommend(res, ks, method="median"):
    """Collect the estimators and pick the recommended K.

    method "median" (default): median of the estimators that produced a
    value inside the swept range (an extrapolated zero crossing is left out).
    One estimator going wrong then does not move the answer; the spread
    (max - min of the values used) says how much they agree.
    Any name of ESTIMATORS picks that estimator alone."""
    est = {
        "bd": res.bd_k_opt,
        "fall": res.bd_signed_fall_fit.k_opt if res.bd_signed_fall_fit else None,
        "segments": res.bd_k_from_segments,
        "integral": res.integral_fit.k_opt if res.integral_fit else None,
        "phase": res.phase_fit.k_opt if res.phase_fit else None,
        "exp": res.exp_k,
    }
    res.estimates = {name: (float(v) if v is not None and np.isfinite(v) else None)
                     for name, v in est.items()}
    if len(ks):
        lo, hi = float(np.min(ks)), float(np.max(ks))
    else:
        lo, hi = -math.inf, math.inf
    in_range = {name: v for name, v in res.estimates.items()
                if v is not None and lo <= v <= hi}
    if method in ESTIMATORS:
        v = res.estimates.get(method)
        res.k_opt = v
        res.k_opt_source = T(ESTIMATOR_LABELS[method]) if v is not None else ""
        res.k_spread = None
        return res
    if not in_range:
        res.k_opt = None
        res.k_opt_source = ""
        res.k_spread = None
        res.notes.append(T("aucun estimateur n'a donné de K dans la plage balayée"))
        return res
    vals = np.asarray(list(in_range.values()), dtype=float)
    res.k_opt = float(np.median(vals))
    res.k_opt_source = T("médiane de %d estimateur(s) : %s") % (
        len(vals), ", ".join(sorted(in_range)))
    res.k_spread = float(vals.max() - vals.min()) if len(vals) > 1 else 0.0
    return res


# ---------------------------------------------------------------------------
# Searching K instead of sweeping every value (KAPAT's bisection / secant)
# ---------------------------------------------------------------------------
def secant_next(ks, done):
    """The next K to measure when narrowing the zero crossing of the
    integral area instead of measuring every K of the grid ks (sorted).
    done: {k: area, nan when the measurement failed}. Returns (k, why):
    k is None when the search is over; why is "ends", "secant",
    "neighbours" or "grid" (no sign change between the ends, or a failed
    measurement: the rest of the grid is measured, like KAPAT)."""
    ks = list(ks)
    for k in (ks[0], ks[-1]):
        if k not in done:
            return k, "ends"
    vals = {k: done[k] for k in ks if k in done}
    f0, f1 = vals[ks[0]], vals[ks[-1]]

    def rest_of_grid():
        for k in ks:
            if k not in done:
                return k, "grid"
        return None, "grid"

    if any(not math.isfinite(v) for v in vals.values()) or not (f0 * f1 < 0):
        return rest_of_grid()
    s0 = f0 > 0
    idx = [i for i, k in enumerate(ks) if k in vals]
    hi = min(i for i in idx if (vals[ks[i]] > 0) != s0)
    lo = max(i for i in idx if i < hi and (vals[ks[i]] > 0) == s0)
    if hi - lo <= 1:
        # bracket closed: one more K on each side for the other estimators
        for i in (lo - 1, hi + 1, lo - 2, hi + 2):
            if 0 <= i < len(ks) and ks[i] not in done:
                if len(done) < 6 or i in (lo - 1, hi + 1):
                    return ks[i], "neighbours"
        return None, "neighbours"
    klo, khi = ks[lo], ks[hi]
    flo, fhi = vals[klo], vals[khi]
    guess = klo - flo * (khi - klo) / (fhi - flo)
    step = (ks[-1] - ks[0]) / max(1, len(ks) - 1)
    i = int(round((guess - ks[0]) / step)) if step > 0 else lo + 1
    # the interval shrinks by a quarter at least: no slow regula falsi
    margin = max(1, (hi - lo) // 4) if hi - lo > 3 else 1
    i = min(max(i, lo + margin), hi - margin)
    return ks[i], "secant"


def single_k_area(t, force, plan, slow_v, fast_v, slow_half_s, fast_half_s,
                  smooth_time=0.0, sensor_delay=0.0):
    """Integral area of one K measured alone (the search's value)."""
    r = analyse_sweep(t, force, [plan], slow_v, fast_v, slow_half_s, fast_half_s,
                      smooth_time=smooth_time, sensor_delay=sensor_delay)
    return float(r.per_k[0].integral_area) if r.per_k else float("nan")
