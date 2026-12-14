"""Synthetic sweep for the tests: a first-order nozzle (time constant
K_true) driven by Klipper-style smoothed pressure advance, read by a load
cell at 500 Hz with noise, drift, a small sensor delay and (like the INDX)
an inverted sign. The sweep geometry is the one indx_auto_pa runs: per K a
lead slow leg, then CYCLES x (fast leg, slow leg)."""
from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "klipper_extras"))

from indx_auto_pa.analysis import KPlan  # noqa: E402


def build_plans(ks, tslow, tfast, cycles, warmup):
    plans = []
    legs = []  # (t0, t1, speed_label, k)
    t = 0.0
    for i, k in enumerate(ks):
        lead = tslow * (warmup if i == 0 else 1.0)
        t_start = t
        legs.append((t, t + lead, "slow", k))
        t += lead
        rising, falling = [], []
        for _ in range(cycles):
            rising.append(t)
            legs.append((t, t + tfast, "fast", k))
            t += tfast
            falling.append(t)
            legs.append((t, t + tslow, "slow", k))
            t += tslow
        plans.append(KPlan(k=k, t_start=t_start, t_end=t, rising=rising,
                           falling=falling))
    return plans, legs, t


def simulate(k_true=0.035, ks=None, slow_v=0.8, fast_v=8.0, tslow=1.0,
             tfast=0.25, cycles=8, warmup=4.0, smooth=0.04, rate=500.0,
             gain=-120.0, noise=4.0, drift=60.0, delay=0.004, seed=1):
    if ks is None:
        ks = [round(0.005 * i, 4) for i in range(1, 17)]
    plans, legs, t_total = build_plans(ks, tslow, tfast, cycles, warmup)
    dt = 0.0002
    tt = np.arange(0.0, t_total + 0.5, dt)
    v = np.full(len(tt), slow_v)
    kk = np.full(len(tt), ks[-1])
    for t0, t1, label, k in legs:
        m = (tt >= t0) & (tt < t1)
        v[m] = fast_v if label == "fast" else slow_v
        kk[m] = k
    # Klipper smooths the pressure advanced extruder position with a
    # triangular window of total width smooth_time, centred on each instant.
    hw = max(1, int(round(0.5 * smooth / dt)))
    kernel = np.concatenate([np.arange(1, hw + 1), np.arange(hw - 1, 0, -1)]).astype(float)
    kernel /= kernel.sum()
    v_s = np.convolve(v, kernel, mode="same")
    dv_s = np.gradient(v_s, dt)
    v_ext = v_s + kk * dv_s
    # first-order nozzle: k_true * dP/dt = v_ext - P
    p = np.empty(len(tt))
    p[0] = slow_v
    a = dt / k_true
    for i in range(1, len(tt)):
        p[i] = p[i - 1] + a * (v_ext[i - 1] - p[i - 1])
    rng = np.random.default_rng(seed)
    ts = np.arange(0.0, t_total, 1.0 / rate)
    p_s = np.interp(ts - delay, tt, p)
    force = gain * p_s + drift * ts / t_total + 1500.0 + rng.normal(0, noise, len(ts))
    return ts, force, plans


def simulate_timeline(legs, pa_changes, t_total, k_true=0.035, smooth=0.04,
                      rate=500.0, gain=-120.0, noise=4.0, delay=0.003, seed=1,
                      base=1500.0):
    """Force read by the load cell for an arbitrary extruder timeline.
    legs: list of (t0, t1, e_rate mm/s). pa_changes: list of (t, K), the K
    in force from t on. Same physics as simulate()."""
    dt = 0.0002
    tt = np.arange(0.0, t_total + 0.5, dt)
    v = np.zeros(len(tt))
    for t0, t1, rate_e in legs:
        v[(tt >= t0) & (tt < t1)] = rate_e
    kk = np.zeros(len(tt))
    for t0, k in sorted(pa_changes):
        kk[tt >= t0] = k
    hw = max(1, int(round(0.5 * smooth / dt)))
    kernel = np.concatenate([np.arange(1, hw + 1), np.arange(hw - 1, 0, -1)]).astype(float)
    kernel /= kernel.sum()
    v_s = np.convolve(v, kernel, mode="same")
    v_ext = v_s + kk * np.gradient(v_s, dt)
    p = np.empty(len(tt))
    p[0] = 0.0
    a = dt / k_true
    for i in range(1, len(tt)):
        p[i] = p[i - 1] + a * (v_ext[i - 1] - p[i - 1])
    rng = np.random.default_rng(seed)
    ts = np.arange(0.0, t_total, 1.0 / rate)
    force = gain * np.interp(ts - delay, tt, p) + base + rng.normal(0, noise, len(ts))
    return ts, force


def flow_force_steady(q, q_melt=22.0, q_skip=30.0):
    """Steady back-pressure (g) at flow q (mm3/s): a shear-thinning power
    law, an upward break past q_melt (melt limit), a collapse past q_skip
    (the extruder skips)."""
    f = 60.0 * np.power(np.maximum(q, 0.0), 0.6) + np.where(q > 0, 40.0, 0.0)
    over = np.maximum(q - q_melt, 0.0)
    f = f + 25.0 * over ** 2
    f_skip = 60.0 * q_skip ** 0.6 + 40.0 + 25.0 * max(q_skip - q_melt, 0.0) ** 2
    return np.where(q > q_skip, 0.55 * f_skip, f)


def simulate_flow(legs, t_total, area, q_melt=22.0, q_skip=30.0, tau=0.15,
                  rate=500.0, gain=-1.0, noise=6.0, delay=0.003, seed=1,
                  base=1500.0):
    """Load cell force for E-only legs (t0, t1, mm/s of filament)."""
    dt = 0.001
    tt = np.arange(0.0, t_total + 0.5, dt)
    q = np.zeros(len(tt))
    for t0, t1, rate_e in legs:
        q[(tt >= t0) & (tt < t1)] = rate_e * area
    target = flow_force_steady(q, q_melt, q_skip)
    p = np.empty(len(tt))
    p[0] = 0.0
    a = dt / tau
    for i in range(1, len(tt)):
        p[i] = p[i - 1] + a * (target[i - 1] - p[i - 1])
    rng = np.random.default_rng(seed)
    ts = np.arange(0.0, t_total, 1.0 / rate)
    qs = np.interp(ts - delay, tt, q)
    sigma = noise * (1.0 + 1.5 * np.maximum(qs - q_melt, 0.0))
    sigma = np.where(qs > q_skip, noise * 30.0, sigma)
    force = gain * np.interp(ts - delay, tt, p) + base + rng.normal(0.0, 1.0, len(ts)) * sigma
    return ts, force


def simulate_retract(legs, t_total, area, tau=0.15, tau_suction=0.8, gain_per_mm=-1600.0,
                     rate=500.0, noise=6.0, delay=0.003, seed=1, base=1500.0):
    """Nozzle pressure as compressed filament x (mm): the extruder pushes it
    in (or pulls it back, retraction), the melt flows out at x / tau, a
    suction (x < 0) relaxes at x / tau_suction. Force = gain_per_mm * x."""
    dt = 0.0005
    tt = np.arange(0.0, t_total + 0.5, dt)
    v = np.zeros(len(tt))
    for t0, t1, rate_e in legs:
        v[(tt >= t0) & (tt < t1)] = rate_e
    x = np.zeros(len(tt))
    for i in range(1, len(tt)):
        xi = x[i - 1]
        out = xi / tau if xi > 0 else xi / tau_suction
        x[i] = xi + dt * (v[i - 1] - out)
    rng = np.random.default_rng(seed)
    ts = np.arange(0.0, t_total, 1.0 / rate)
    force = gain_per_mm * np.interp(ts - delay, tt, x) + base + rng.normal(0.0, noise, len(ts))
    return ts, force
