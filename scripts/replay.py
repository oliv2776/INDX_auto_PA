#!/usr/bin/env python3
"""Re-run the analysis on a saved INDX_AUTO_PA or INDX_MAX_FLOW capture (the
.json and .npz pair in ~/printer_data/config/indx_auto_pa), for example with
another sensor delay, estimator or margin, and write a new HTML report.

  python3 scripts/replay.py ~/printer_data/config/indx_auto_pa/PLA_215C_....json \
      [--sensor-delay 0.003] [--estimator median] [--html out.html]
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "klipper_extras"))
from indx_auto_pa import analysis as an  # noqa: E402
from indx_auto_pa import flow as fl  # noqa: E402
from indx_auto_pa import report as rp  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("json")
    ap.add_argument("--sensor-delay", type=float, default=None)
    ap.add_argument("--estimator", default=None,
                    choices=("median",) + an.ESTIMATORS)
    ap.add_argument("--derate", type=float, default=None,
                    help="max flow: margin taken off the limit (0.15 = 15 %%)")
    ap.add_argument("--html", default=None)
    a = ap.parse_args()

    meta = json.load(open(a.json, encoding="utf-8"))
    raw = np.load(os.path.splitext(a.json)[0] + ".npz")
    t, force = raw["t"].astype(float), raw["force"].astype(float)
    if meta.get("kind") == "max_flow":
        return replay_flow(a, meta, raw, t, force)
    plans = [an.KPlan(k=p["k"], t_start=p["t_start"], t_end=p["t_end"],
                      rising=p["rising"], falling=p["falling"]) for p in meta["plans"]]
    area = meta.get("filament_area", 3.141592653589793 * 0.875 ** 2)
    delay = meta["sensor_delay"] if a.sensor_delay is None else a.sensor_delay
    est = a.estimator or meta.get("estimator", "median")
    res = an.analyse_sweep(t, force, plans, slow_v=meta["vfr_low"] / area,
                           fast_v=meta["vfr"] / area, slow_half_s=meta["tslow"],
                           fast_half_s=meta["tfast"], smooth_time=meta["smooth_time"],
                           sensor_delay=delay)
    an.recommend(res, [p.k for p in plans], method=est)
    for name in an.ESTIMATORS:
        v = res.estimates.get(name)
        print("%-44s %s" % (an.ESTIMATOR_LABELS[name], "%.4f" % v if v is not None else "-"))
    print("K recommandé : %s (%s)" % ("%.4f" % res.k_opt if res.k_opt is not None else "-",
                                       res.k_opt_source))
    for n in res.notes:
        print("note :", n)
    meta = dict(meta, sensor_delay=delay, estimator=est)
    out = a.html or os.path.splitext(a.json)[0] + "_replay.html"
    with open(out, "w", encoding="utf-8") as f:
        f.write(rp.build_html(res, meta, t, force, plans))
    print("Rapport :", out)


def replay_flow(a, meta, raw, t, force):
    delay = meta["sensor_delay"] if a.sensor_delay is None else a.sensor_delay
    derate = meta["derate"] if a.derate is None else a.derate
    levels = [fl.FlowLevel(flow=lv["flow"], feed=lv["feed"], t_start=lv["t_start"],
                           t_end=lv["t_end"]) for lv in meta["levels"]]
    h = raw["heater"] if "heater" in raw.files else np.zeros((0, 4))
    # heater rows: (time relative to the sweep origin, temp, target, power)
    res = fl.analyse_flow(t, force, levels, tuple(meta["tare_window"]),
                          settle_frac=meta["settle"],
                          heater_t=h[:, 0] if len(h) else None,
                          heater_temp=h[:, 1] if len(h) else None,
                          heater_target=h[:, 2] if len(h) else None,
                          heater_power=h[:, 3] if len(h) else None,
                          sensor_delay=delay, derate=derate)
    for key, val in res.markers().items():
        print("%-40s %s" % (fl.MARKER_LABELS[key], "%.1f mm³/s" % val if val is not None else "-"))
    print("débit max conseillé : %s%s" % (
        "%.1f mm³/s" % res.recommended_max_flow if res.recommended_max_flow is not None else "-",
        " (aucune limite atteinte)" if res.above_range else ""))
    for n in res.notes:
        print("note :", n)
    meta = dict(meta, sensor_delay=delay, derate=derate)
    out = a.html or os.path.splitext(a.json)[0] + "_replay.html"
    with open(out, "w", encoding="utf-8") as f:
        f.write(rp.build_flow_html(res, meta, t, force))
    print("Rapport :", out)


if __name__ == "__main__":
    main()
