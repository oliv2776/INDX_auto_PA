# INDX auto PA - the measured K calibrated on K validated by printing
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# Idea from CNC Kitchen's PrusaPATuner (annotate a known-good K, fit the
# estimator weights to it). Here, without the raw cost terms: every profile
# whose K was validated on a print ("known K") gives a pair (known K, the
# estimates of the measurement it was compared with). With one pair, the
# median estimate is scaled by known / measured. With two or more, each
# estimator gets its own scale and a weight from its leave-one-out error,
# and the calibrated K is the weighted mean of the scaled estimates: the
# estimators that track the prints best count most.
#
# Pure Python (no numpy): the web page shows the same numbers.
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
from __future__ import annotations

from .i18n import T

ESTIMATORS = ("bd", "fall", "segments", "integral", "phase", "exp")


def _median(v):
    v = sorted(v)
    n = len(v)
    if not n:
        return None
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def pairs(profiles):
    """[{name, known, measured, estimates}] from the profiles' known_k."""
    out = []
    for name in sorted(profiles):
        kk = (profiles[name] or {}).get("known_k") or {}
        try:
            known = float(kk.get("value") or 0.0)
            measured = float(kk.get("measured") or 0.0)
        except (TypeError, ValueError):
            continue
        if known <= 0.0 or measured <= 0.0:
            continue
        est = {}
        for e, x in (kk.get("estimates") or {}).items():
            try:
                if x is not None and float(x) > 0.0:
                    est[e] = float(x)
            except (TypeError, ValueError):
                pass
        out.append({"name": name, "known": known, "measured": measured, "estimates": est})
    return out


def predict(model, estimates, measured):
    """The calibrated K for a measurement (its estimates and median K)."""
    if not model:
        return measured
    if model.get("mode") == "weighted":
        num = den = 0.0
        for e, w in model["weights"].items():
            x = (estimates or {}).get(e)
            if x:
                num += w * model["scales"][e] * x
                den += w
        if den > 0:
            return num / den
    if measured is None:
        return None
    return model["scale"] * measured


def fit(prs):
    """The model, or None without a validated K."""
    n = len(prs)
    if not n:
        return None
    model = {"n": n, "scale": _median([p["known"] / p["measured"] for p in prs]),
             "scales": {}, "weights": {}, "errors": {}, "mode": "scale"}
    if n >= 2:
        need = max(2, (n + 1) // 2)
        for e in ESTIMATORS:
            pe = [(p["known"], p["estimates"][e]) for p in prs if p["estimates"].get(e)]
            if len(pe) < need:
                continue
            s_e = _median([k / x for k, x in pe])
            errs = []
            for i, (k, x) in enumerate(pe):
                if len(pe) >= 3:
                    s = _median([kk / xx for j, (kk, xx) in enumerate(pe) if j != i])
                else:
                    s = s_e
                errs.append(abs(k - s * x) / k)
            err = _median(errs)
            model["scales"][e] = s_e
            model["errors"][e] = err
            model["weights"][e] = 1.0 / (err + 0.02) ** 2
        if model["weights"]:
            model["mode"] = "weighted"
    rows = []
    for p in prs:
        cal = predict(model, p["estimates"], p["measured"])
        rows.append({"name": p["name"], "known": p["known"], "measured": p["measured"],
                     "calibrated": cal})
    model["pairs"] = rows
    model["err_before"] = _median([abs(r["known"] - r["measured"]) / r["known"] for r in rows])
    model["err_after"] = _median([abs(r["known"] - r["calibrated"]) / r["known"]
                                  for r in rows if r["calibrated"]])
    return model


def apply(res, model):
    """analysis.SweepResult: k_opt becomes the calibrated K (the measured
    median is kept in k_measured). model: fit() plus "enabled"."""
    if not model or not model.get("enabled") or res.k_opt is None:
        return res
    cal = predict(model, res.estimates, res.k_opt)
    if cal is None or not cal > 0:
        return res
    res.k_measured = res.k_opt
    res.k_opt = float(cal)
    res.k_opt_source = (res.k_opt_source + T(" · recalé sur %d impression(s) : mesuré %.4f")
                        % (model["n"], res.k_measured))
    return res
