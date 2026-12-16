# INDX auto PA - self-contained HTML report (inline SVG, no JavaScript)
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
from __future__ import annotations

import html
import math

import numpy as np

from . import analysis as an
from .i18n import I18N, T

# = __init__.PROPOSAL_LABELS (French; T() at use)
PROPOSAL_LABELS = {"flow": "Débit max", "balance": "Compromis", "quality": "Qualité"}

W, H = 620, 260
ML, MR, MT, MB = 64, 16, 46, 44
COLORS = ["#2a6fdb", "#d1495b", "#2e933c", "#e09f3e", "#7b4fa0", "#1b9aaa", "#8c5a3c",
          "#5c6b73"]


def _finite(vals):
    return [v for v in vals if v is not None and isinstance(v, (int, float)) and math.isfinite(v)]


def _nice(lo, hi):
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return 0.0, 1.0
    if hi - lo < 1e-12:
        pad = abs(hi) * 0.1 or 1.0
        return lo - pad, hi + pad
    pad = 0.06 * (hi - lo)
    return lo - pad, hi + pad


def _fmt(v):
    if v == 0:
        return "0"
    a = abs(v)
    if a >= 1000:
        return "%.0f" % v
    if a >= 10:
        return "%.1f" % v
    if a >= 0.1:
        return "%.2f" % v
    return "%.3f" % v


def svg_chart(title, series, xlabel, ylabel, vlines=(), hline=None, legend="top"):
    """series: list of (label, xs, ys, style) with style 'line', 'dots' or
    'both'. vlines: list of (x, label). Returns an <svg> string."""
    xs_all = [x for _, xs, ys, _ in series for x, y in zip(xs, ys)
              if y is not None and math.isfinite(y)]
    ys_all = [y for _, xs, ys, _ in series for y in ys if y is not None and math.isfinite(y)]
    xs_all += [x for x, _ in vlines if x is not None]
    if hline is not None:
        ys_all.append(hline)
    if not xs_all or not ys_all:
        return T("<p><em>%s : pas de données</em></p>") % html.escape(title)
    x0, x1 = _nice(min(xs_all), max(xs_all))
    y0, y1 = _nice(min(ys_all), max(ys_all))
    pw, ph = W - ML - MR, H - MT - MB

    def px(x):
        return ML + (x - x0) / (x1 - x0) * pw

    def py(y):
        return MT + (1.0 - (y - y0) / (y1 - y0)) * ph

    out = [T('<svg viewBox="0 0 %d %d" width="100%%" style="max-width:%dpx" '
           'xmlns="http://www.w3.org/2000/svg" font-family="sans-serif" font-size="11">')
           % (W, H, W)]
    out.append('<text x="%d" y="16" font-size="13" font-weight="bold">%s</text>'
               % (ML, html.escape(title)))
    for i in range(6):
        gy = y0 + (y1 - y0) * i / 5.0
        out.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" stroke="#e4e4e4"/>'
                   % (ML, W - MR, py(gy), py(gy)))
        out.append('<text x="%d" y="%.1f" text-anchor="end">%s</text>'
                   % (ML - 4, py(gy) + 4, _fmt(gy)))
        gx = x0 + (x1 - x0) * i / 5.0
        out.append('<text x="%.1f" y="%d" text-anchor="middle">%s</text>'
                   % (px(gx), H - MB + 16, _fmt(gx)))
    out.append('<text x="%.1f" y="%d" text-anchor="middle">%s</text>'
               % (ML + pw / 2, H - 6, html.escape(xlabel)))
    out.append('<text x="14" y="%.1f" text-anchor="middle" transform="rotate(-90 14 %.1f)">'
               '%s</text>' % (MT + ph / 2, MT + ph / 2, html.escape(ylabel)))
    out.append('<rect x="%d" y="%d" width="%d" height="%d" fill="none" stroke="#999"/>'
               % (ML, MT, pw, ph))
    if hline is not None and y0 <= hline <= y1:
        out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#555" '
                   'stroke-dasharray="4 3"/>' % (ML, W - MR, py(hline), py(hline)))
    for i, (x, label) in enumerate(vlines):
        if x is None or not (x0 <= x <= x1):
            continue
        # labels above the frame, staggered, clear of the legend and the data
        ly = MT - 4 - 13 * (i % 2)
        out.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="#111" '
                   'stroke-width="1.5"/>' % (px(x), px(x), ly + 3 if label else MT, MT + ph))
        out.append('<text x="%.1f" y="%d" font-weight="bold" text-anchor="middle">%s</text>'
                   % (px(x), ly - 1, html.escape(label)))
    legend_x = ML + 8
    for i, (label, xs, ys, style) in enumerate(series):
        color = COLORS[i % len(COLORS)]
        pts = [(px(x), py(y)) for x, y in zip(xs, ys) if y is not None and math.isfinite(y)]
        if style in ("line", "both") and len(pts) > 1:
            out.append('<polyline fill="none" stroke="%s" stroke-width="1.6" points="%s"/>'
                       % (color, " ".join("%.1f,%.1f" % p for p in pts)))
        if style in ("dots", "both"):
            for p in pts:
                out.append('<circle cx="%.1f" cy="%.1f" r="2.6" fill="%s"/>' % (p[0], p[1], color))
        if label:
            n_leg = sum(1 for s_ in series if s_[0])
            ly = (MT + 14 + 14 * i) if legend == "top" else (MT + ph - 10 - 14 * (n_leg - 1 - i))
            out.append('<rect x="%d" y="%d" width="10" height="3" fill="%s"/>'
                       % (W - MR - 170, ly - 4, color))
            out.append('<text x="%d" y="%d">%s</text>'
                       % (W - MR - 156, ly, html.escape(label)))
    del legend_x
    out.append("</svg>")
    return "\n".join(out)


def _cycle_trace(t, force, plan, slow_half, fast_half, sign):
    """The median cycle of one K: force tared on its slow baseline, on a
    common time axis starting slow_half before the rise."""
    grid = np.arange(-0.3 * slow_half, fast_half + 0.6 * slow_half, 0.002)
    traces = []
    for i, (r, f) in enumerate(zip(plan.rising, plan.falling)):
        if i == 0 and len(plan.rising) >= 3:
            continue
        m = (t >= r - slow_half) & (t <= f + slow_half)
        if int(m.sum()) < 20:
            continue
        tt = t[m] - r
        yy = force[m] * sign
        base_m = (tt >= -0.85 * slow_half) & (tt <= -0.05 * slow_half)
        if int(base_m.sum()) < 4:
            continue
        yy = yy - np.median(yy[base_m])
        traces.append(np.interp(grid, tt, yy))
    if not traces:
        return grid, None
    return grid, np.median(np.vstack(traces), axis=0)


def build_html(res, meta, t, force, plans):
    t = np.asarray(t, dtype=float) - float(meta.get("sensor_delay", 0.0))
    force = np.asarray(force, dtype=float)
    ks = [r.k for r in res.per_k]
    kopt = res.k_opt
    title = "INDX auto PA - %s %.0f C" % (meta.get("filament") or "filament", meta.get("temp") or 0)
    parts = ["<!DOCTYPE html><html lang='%s'><head><meta charset='utf-8'>" % I18N.language(),
             "<title>%s</title>" % html.escape(title),
             T("<style>body{font-family:sans-serif;max-width:680px;margin:auto;padding:12px;"
             "color:#222}td,th{padding:3px 8px;text-align:right;border-bottom:1px solid #ddd}"
             "th{background:#f3f3f3}table{border-collapse:collapse;font-size:13px}"
             ".k{font-size:28px;font-weight:bold}.warn{color:#b00}</style></head><body>"),
             "<h1 style='font-size:20px'>%s</h1>" % html.escape(title),
             "<p>%s</p>" % html.escape(meta.get("created", ""))]
    if kopt is not None:
        parts.append(T("<p>K recommandé : <span class='k'>%.4f</span><br>%s</p>")
                     % (kopt, html.escape(res.k_opt_source)))
        if res.k_spread is not None:
            parts.append(T("<p>Écart entre les estimateurs : %.4f%s</p>") % (
                res.k_spread, T(" <span class='warn'>(désaccord : à vérifier)</span>")
                if res.k_spread > 3 * meta.get("kstep", 0.005) else ""))
    else:
        parts.append(T("<p class='warn'>Pas de K fiable : voir les notes.</p>"))
    parts.append(T("<table><tr><th>Estimateur</th><th>K</th></tr>"))
    for name in an.ESTIMATORS:
        v = res.estimates.get(name)
        ci = ""
        if name == "exp" and res.exp_ci:
            ci = T(" (90 %% : %.4f - %.4f)") % (res.exp_ci[0], res.exp_ci[1])
        parts.append("<tr><td style='text-align:left'>%s</td><td>%s</td></tr>"
                     % (html.escape(T(an.ESTIMATOR_LABELS[name])),
                        ("%.4f" % v + ci) if v is not None else "-"))
    parts.append("</table>")
    parts.append(T("<p>Signal : %.0f g entre débit lent et rapide, bruit %.1f g, %.0f Hz. "
                 "Débits %.1f / %.1f mm³/s, %d cycles par K, wobble %s %.2f mm, "
                 "smooth_time %.3f s, délai capteur %.1f ms.</p>") % (
                     res.force_delta if res.force_delta == res.force_delta else 0,
                     res.noise_std if res.noise_std == res.noise_std else 0,
                     res.sample_rate_hz, meta.get("vfr_low", 0), meta.get("vfr", 0),
                     meta.get("cycles", 0), meta.get("wobble_axis", ""),
                     meta.get("wobble", 0), meta.get("smooth_time", 0),
                     1000 * meta.get("sensor_delay", 0)))
    vl = [(kopt, "K=%.4f" % kopt)] if kopt is not None else []

    # median cycle at low K, best K and high K
    if plans:
        picks = [plans[0], plans[-1]]
        if kopt is not None:
            best = min(plans, key=lambda p: abs(p.k - kopt))
            picks = [plans[0], best, plans[-1]]
        series = []
        for p in picks:
            g, y = _cycle_trace(t, force, p, meta.get("tslow", 1.0),
                                meta.get("tfast", 0.25), res.force_sign)
            if y is not None:
                series.append(("K=%.4f" % p.k, list(g * 1000.0), list(y), "line"))
        parts.append(svg_chart(T("Cycle médian (force recalée sur le débit lent)"), series,
                               T("temps depuis le passage au débit rapide (ms)"),
                               T("force (g)"), vlines=[(0.0, ""), (meta.get("tfast", 0.25) * 1000.0, "")]))
        parts.append(T("<p style='font-size:13px'>K trop bas : la force monte et redescend "
                     "lentement (traîne). K trop haut : pic au départ, creux à l'arrêt.</p>"))

    cost = [c if math.isfinite(c) else None for c in res.bd_cost]
    parts.append(svg_chart(T("Coût composite bd_pressure (plus bas = mieux)"),
                           [("", ks, cost, "both")], "K", T("coût"), vlines=vl))
    fall = [b.medians.get("fall_signed_area") for b in res.bd_per_k]
    parts.append(svg_chart(T("Aire signée de descente (zéro = bon K)"),
                           [("", ks, fall, "both")], "K", "g.s", vlines=vl, hline=0.0))
    kest = [b.medians.get("k_estimate") for b in res.bd_per_k]
    parts.append(svg_chart(T("Estimation par segment (médiane par K)"),
                           [("estimation", ks, kest, "both"), (T("K réglé"), ks, ks, "line")],
                           T("K réglé"), T("K estimé"), vlines=vl))
    areas = [r.integral_area for r in res.per_k]
    parts.append(svg_chart(T("Aire intégrale U1 (zéro = bon K)"),
                           [("", ks, areas, "both")], "K", "g.s", vlines=vl, hline=0.0))
    lags = [r.phase_lag_ms for r in res.per_k]
    parts.append(svg_chart(T("Déphasage force / commande (zéro = bon K)"),
                           [("", ks, lags, "both")], "K", "ms", vlines=vl, hline=0.0))

    parts.append(T("<h2 style='font-size:16px'>Par valeur de K</h2><table><tr><th>K</th>"
                 "<th>cycles ok</th><th>coût</th><th>aire desc.</th><th>K estimé</th>"
                 "<th>aire U1</th><th>déphasage ms</th></tr>"))
    for i, (pk, bk) in enumerate(zip(res.per_k, res.bd_per_k)):
        def f(v, fmt="%.3f"):
            return fmt % v if v is not None and math.isfinite(v) else "-"
        parts.append("<tr><td>%.4f</td><td>%d/%d</td><td>%s</td><td>%s</td><td>%s</td>"
                     "<td>%s</td><td>%s</td></tr>" % (
                         pk.k, bk.n_segments_included, bk.n_segments_total,
                         f(res.bd_cost[i] if i < len(res.bd_cost) else None),
                         f(bk.medians.get("fall_signed_area"), "%.2f"),
                         f(bk.medians.get("k_estimate"), "%.4f"),
                         f(pk.integral_area, "%.2f"), f(pk.phase_lag_ms, "%.1f")))
    parts.append("</table>")
    if res.notes:
        parts.append("<h2 style='font-size:16px'>Notes</h2><ul>%s</ul>" % "".join(
            "<li>%s</li>" % html.escape(n) for n in res.notes))
    parts.append(T("<p style='font-size:12px;color:#666'>INDX_auto_PA, d'après PrusaPATuner "
                 "(CNC Kitchen), KAPAT et autopa. AGPL-3.0.</p></body></html>"))
    return "\n".join(parts)


def build_flow_html(res, meta, t, force):
    from . import flow as fl

    t = np.asarray(t, dtype=float) - float(meta.get("sensor_delay", 0.0))
    force = np.asarray(force, dtype=float)
    title = "INDX max flow - %s %.0f C" % (meta.get("filament") or "filament", meta.get("temp") or 0)
    parts = ["<!DOCTYPE html><html lang='%s'><head><meta charset='utf-8'>" % I18N.language(),
             "<title>%s</title>" % html.escape(title),
             T("<style>body{font-family:sans-serif;max-width:680px;margin:auto;padding:12px;"
             "color:#222}td,th{padding:3px 8px;text-align:right;border-bottom:1px solid #ddd}"
             "th{background:#f3f3f3}table{border-collapse:collapse;font-size:13px}"
             ".k{font-size:28px;font-weight:bold}.warn{color:#b00}</style></head><body>"),
             "<h1 style='font-size:20px'>%s</h1>" % html.escape(title),
             "<p>%s%s</p>" % (html.escape(meta.get("created", "")),
                              T(", ventilateur %.0f %%") % meta["fan_pct"] if meta.get("fan_pct") else "")]
    if res.above_range:
        parts.append(T("<p class='warn'>Aucune limite atteinte jusqu'à %.1f mm³/s : le débit "
                     "max est plus haut, relance avec un MAX plus élevé.</p>")
                     % res.recommended_max_flow)
    elif res.recommended_max_flow is not None:
        parts.append(T("<p>Débit max conseillé : <span class='k'>%.1f mm³/s</span><br>"
                     "limite %.1f mm³/s (%s) moins %.0f %% de marge</p>")
                     % (res.recommended_max_flow, res.limit_flow,
                        html.escape(res.limit_source), 100 * res.derate))
    else:
        parts.append(T("<p class='warn'>Pas de résultat : voir les notes.</p>"))
    parts.append(T("<table><tr><th>Signe</th><th>débit</th></tr>"))
    for key, val in res.markers().items():
        parts.append("<tr><td style='text-align:left'>%s</td><td>%s</td></tr>"
                     % (html.escape(T(fl.MARKER_LABELS[key])),
                        "%.1f mm³/s" % val if val is not None else "-"))
    parts.append("</table>")

    lv = [x for x in res.levels if math.isfinite(x.force_mean)]
    q = [x.flow for x in lv]
    vl = []
    if res.limit_flow is not None:
        vl.append((res.limit_flow, T("limite")))
    if res.recommended_max_flow is not None and not res.above_range:
        vl.append((res.recommended_max_flow, T("conseillé")))
    series = [(T("force moyenne"), q, [x.force_mean for x in lv], "dots")]
    if res.fit is not None and q:
        qq = list(np.linspace(min(q), max(q), 60))
        series.append((T("courbe de base (bas débits)"), qq,
                       [float(res.fit.eval(v)) for v in qq], "line"))
    parts.append(svg_chart(T("Force de poussée selon le débit"), series,
                           T("débit (mm³/s)"), T("force (g)"), vlines=vl, legend="bottom"))
    parts.append(T("<p style='font-size:13px'>Tant que la hotend suit, la force reste sur "
                 "la courbe. Quand elle ne fond plus assez vite, la force décroche vers "
                 "le haut ; quand l'extrudeur saute, elle s'effondre.</p>"))
    parts.append(svg_chart(T("Instabilité de la force (écart-type par palier)"),
                           [("", q, [x.force_std for x in lv], "both")],
                           T("débit (mm³/s)"), "g", vlines=vl))
    temps = [x.temp_mean for x in lv]
    if any(v is not None for v in temps):
        ser = [(T("température moyenne"), q, temps, "both"),
               (T("température mini"), q, [x.temp_min for x in lv], "dots")]
        parts.append(svg_chart(T("Température de buse pendant chaque palier"), ser,
                               T("débit (mm³/s)"), "°C", vlines=vl, hline=meta.get("temp")))
        pw = [100.0 * x.power_mean if x.power_mean is not None else None for x in lv]
        if any(v is not None and math.isfinite(v) for v in pw):
            parts.append(svg_chart(T("Puissance de chauffe"), [("", q, pw, "both")],
                                   T("débit (mm³/s)"), "%", vlines=vl, hline=100.0))
    gaps = [x.gap_max for x in lv]
    if any(v is not None for v in gaps):
        lim = meta.get("model_limit")
        parts.append(svg_chart(T("Écart au modèle de chauffe de Kalico (maxi par palier)"),
                               [("", q, gaps, "both")], T("débit (mm³/s)"), "°C", vlines=vl,
                               hline=(lim - 10.0) if lim else None))
        if lim:
            parts.append(T("<p style='font-size:13px'>Le modèle de chauffe attend la buse plus "
                         "chaude qu'elle n'est quand il compte mal la chaleur que le filament "
                         "emporte. Ligne pointillée : la surveillance de chauffe de l'INDX "
                         "coupe là (Kalico s'arrête à %.0f °C).</p>") % lim)
    if len(t):
        stride = max(1, int(len(t) / 2000))
        y = (force[::stride] - res.tare) * res.force_sign
        parts.append(svg_chart(T("Capture complète (force recalée)"),
                               [("", list(t[::stride]), list(y), "line")],
                               T("temps (s)"), T("force (g)")))

    parts.append(T("<h2 style='font-size:16px'>Par palier</h2><table><tr><th>débit</th>"
                 "<th>filament mm/s</th><th>force g</th><th>écart-type g</th>"
                 "<th>courbe g</th><th>°C</th><th>chauffe %</th><th>écart modèle °C</th></tr>"))

    def f(v, fmt):
        return fmt % v if v is not None and math.isfinite(v) else "-"

    for x in res.levels:
        parts.append("<tr><td>%.1f</td><td>%.2f</td><td>%s</td><td>%s</td><td>%s</td>"
                     "<td>%s</td><td>%s</td><td>%s</td></tr>" % (
                         x.flow, x.feed, f(x.force_mean, "%.0f"), f(x.force_std, "%.1f"),
                         f(float(res.fit.eval(x.flow)) if res.fit is not None else None, "%.0f"),
                         f(x.temp_mean, "%.1f"),
                         f(100 * x.power_mean if x.power_mean is not None else None, "%.0f"),
                         f(x.gap_max, "%.0f")))
    parts.append("</table>")
    if res.notes:
        parts.append("<h2 style='font-size:16px'>Notes</h2><ul>%s</ul>" % "".join(
            "<li>%s</li>" % html.escape(n) for n in res.notes))
    parts.append(T("<p style='font-size:12px;color:#666'>INDX_auto_PA, d'après le module "
                 "Max Flow de PrusaPATuner (CNC Kitchen). AGPL-3.0.</p></body></html>"))
    return "\n".join(parts)


def group_proposals(props):
    """The proposals with the same temperature in one entry ("keys": all of
    them, "why": each reason), in their order."""
    out = []
    for pr in props:
        same = next((g for g in out if pr.get("temp") is not None and g.get("temp") is not None
                     and abs(g["temp"] - pr["temp"]) < 0.5), None)
        if same is None:
            g = dict(pr)
            g["keys"] = [pr["key"]]
            out.append(g)
        else:
            same["keys"].append(pr["key"])
            same["why"] = "%s ; %s" % (same.get("why", ""), pr.get("why", ""))
    return out


def build_temps_html(data):
    """The report of a whole INDX_FLOW_TEMPS series: the three proposals,
    the table of temperatures and the curves of all of them together."""
    rows = data.get("rows") or []
    title = T("INDX températures - %s") % (data.get("filament") or "filament")

    def f(v, fmt, dash="-"):
        return fmt % v if isinstance(v, (int, float)) and math.isfinite(v) else dash

    parts = ["<!DOCTYPE html><html lang='%s'><head><meta charset='utf-8'>" % I18N.language(),
             "<title>%s</title>" % html.escape(title),
             T("<style>body{font-family:sans-serif;max-width:680px;margin:auto;padding:12px;"
             "color:#222}td,th{padding:3px 8px;text-align:right;border-bottom:1px solid #ddd}"
             "th{background:#f3f3f3}table{border-collapse:collapse;font-size:13px}"
             ".k{font-size:24px;font-weight:bold}.warn{color:#b00}.prop{display:flex;gap:10px;"
             "flex-wrap:wrap}.prop div{flex:1 1 190px;border:1px solid #ccc;border-radius:6px;"
             "padding:8px}.prop .on{border:2px solid #2a6fdb}.m{color:#666;font-size:12px}"
             "</style></head><body>"),
             "<h1 style='font-size:20px'>%s</h1>" % html.escape(title),
             "<p>%s · %s °C%s</p>" % (
                 html.escape(data.get("created", "")),
                 ", ".join("%.0f" % r["temp"] for r in rows),
                 T(" · débit visé %.1f mm³/s") % data["target"] if data.get("target") else "")]
    props = group_proposals(data.get("proposals") or [])
    if props:
        parts.append(T("<h2 style='font-size:16px'>Propositions</h2><div class='prop'>"))
        for pr in props:
            on = pr.get("temp") is not None and data.get("applied") is not None \
                and abs(pr["temp"] - data["applied"]) < 0.5
            if pr.get("temp") is None:
                body = "<p class='m'>%s</p>" % html.escape(pr.get("why", ""))
            else:
                body = (T("<span class='k'>%.0f °C</span><br>%s mm³/s, parois extérieures %s "
                        "mm³/s<br><span class='m'>%s</span>")
                        % (pr["temp"], ("&gt; %.1f" if pr.get("above_range") else "%.1f") % pr["max_flow"],
                           f(pr.get("external"), "%.1f"), html.escape(pr.get("why", ""))))
            parts.append("<div%s><b>%s</b>%s<br>%s</div>" % (
                " class='on'" if on else "",
                html.escape(" · ".join(T(PROPOSAL_LABELS.get(k, k)) for k in pr["keys"])),
                T(" (dans le profil)") if on else "", body))
        parts.append("</div>")
        parts.append(T("<p class='m'>Le test ne voit que la fusion. Plus froid : détails plus "
                     "nets, moins de coulures et de fils. Plus chaud : meilleure adhésion entre "
                     "couches (important pour l'ABS et l'ASA), que ce test ne mesure pas.</p>"))

    parts.append(T("<h2 style='font-size:16px'>Par température</h2><table><tr><th>°C</th>"
                 "<th>conseillé</th><th>limite</th><th style='text-align:left'>signe</th><th>parois ext.</th>"
                 "<th>arrêt</th><th>rapport</th></tr>"))
    for r in rows:
        if r.get("error"):
            parts.append(T("<tr><td>%.0f</td><td colspan='6' style='text-align:left' "
                         "class='warn'>non mesuré : %s</td></tr>") % (r["temp"], html.escape(r["error"])))
            continue
        stop = (T("coupure à %.1f") % r["cut_flow"]) if r.get("cut_flow") is not None \
            else (T("arrêté") if r.get("stopped") else "")
        parts.append("<tr><td>%.0f</td><td>%s</td><td>%s</td><td style='text-align:left'>%s</td>"
                     "<td>%s</td><td class='warn'>%s</td><td>%s</td></tr>" % (
                         r["temp"],
                         (("&gt; %.1f" if r.get("above_range") else "%.1f") % r["max_flow"])
                         if r.get("max_flow") is not None else "-",
                         f(r.get("limit"), "%.1f"), html.escape(r.get("source") or ""),
                         f(r.get("external"), "%.1f"), stop,
                         "<a href='%s.html'>%s</a>" % (html.escape(r["result"]), T("voir"))
                         if r.get("result") else ""))
    parts.append("</table>")

    ok = [r for r in rows if not r.get("error") and r.get("levels")]

    def used(r, key, scale=1.0):
        lv = r["levels"]
        xs, ys = [], []
        for i, q in enumerate(lv["flow"]):
            v = lv[key][i]
            if lv["used"][i] and v is not None:
                xs.append(q)
                ys.append(v * scale)
        return xs, ys

    if ok:
        ser = [("%.0f °C" % r["temp"],) + used(r, "force_mean") + ("both",) for r in ok]
        parts.append(svg_chart(T("Force de poussée selon le débit"), ser, T("débit (mm³/s)"),
                               T("force (g)"), legend="bottom"))
        cut = [r for r in ok if r.get("cut_flow") is not None]
        parts.append(T("<p style='font-size:13px'>Plus la courbe est basse, plus le plastique "
                     "coule facilement. Elle décroche vers le haut quand la hotend ne fond "
                     "plus assez vite.%s</p>") % (
                         T(" Les paliers à partir d'une coupure de chauffe sont retirés.") if cut else ""))
        temps = [r["temp"] for r in ok]
        parts.append(svg_chart(T("Débit conseillé selon la température"), [
            (T("débit max conseillé"), temps, [r.get("max_flow") for r in ok], "both"),
            (T("parois extérieures"), temps, [r.get("external") for r in ok], "both"),
            (T("coupure de chauffe"), [r["temp"] for r in cut], [r["cut_flow"] for r in cut], "dots")],
            "°C", "mm³/s", legend="bottom"))
        parts.append(svg_chart(T("Instabilité de la force (écart-type par palier)"),
                               [("%.0f °C" % r["temp"],) + used(r, "force_std") + ("both",) for r in ok],
                               T("débit (mm³/s)"), "g"))
        if any(any(v is not None for v in r["levels"]["power_mean"]) for r in ok):
            parts.append(svg_chart(T("Puissance de chauffe"),
                                   [("%.0f °C" % r["temp"],) + used(r, "power_mean", 100.0) + ("both",)
                                    for r in ok], T("débit (mm³/s)"), "%", hline=100.0,
                                   legend="bottom"))
    if ok and any(any(v is not None for v in (r["levels"].get("model_gap") or [])) for r in ok):
        parts.append(svg_chart(T("Écart au modèle de chauffe de Kalico (maxi par palier)"),
                               [("%.0f °C" % r["temp"],) + used(r, "model_gap") + ("both",) for r in ok],
                               T("débit (mm³/s)"), "°C"))
    for r in rows:
        if r.get("notes"):
            parts.append("<details><summary>%s</summary><ul>%s</ul></details>" % (
                T("Notes à %.0f °C") % r["temp"],
                "".join("<li>%s</li>" % html.escape(n) for n in r["notes"])))
    parts.append(T("<p style='font-size:12px;color:#666'>INDX_auto_PA, d'après le module "
                 "Max Flow de PrusaPATuner (CNC Kitchen). AGPL-3.0.</p></body></html>"))
    return "\n".join(parts)


# -- curve data for the web interface (stored in the result's .json) --------
def _clean(v, nd=4):
    if v is None:
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return round(v, nd) if math.isfinite(v) else None


def _clean_list(vals, nd=4):
    return [_clean(v, nd) for v in vals]


def pa_curves(res, meta, t, force, plans):
    """Per K estimator curves and the median cycle of every K."""
    t = np.asarray(t, dtype=float) - float(meta.get("sensor_delay", 0.0))
    force = np.asarray(force, dtype=float)
    out = {
        "ks": [p.k for p in res.per_k],
        "bd_cost": _clean_list(res.bd_cost),
        "fall_area": _clean_list([b.medians.get("fall_signed_area") for b in res.bd_per_k]),
        "k_estimate": _clean_list([b.medians.get("k_estimate") for b in res.bd_per_k], 5),
        "integral_area": _clean_list([r.integral_area for r in res.per_k]),
        "phase_lag_ms": _clean_list([r.phase_lag_ms for r in res.per_k], 3),
        "exp_k": _clean_list(list(res.exp_per_k or []), 5),
        "segments_ok": [b.n_segments_included for b in res.bd_per_k],
        "segments_total": [b.n_segments_total for b in res.bd_per_k],
    }
    grid = None
    traces = []
    for p in plans:
        g, y = _cycle_trace(t, force, p, meta.get("tslow", 1.0), meta.get("tfast", 0.25),
                            res.force_sign)
        if grid is None:
            grid = g
        traces.append(None if y is None else _clean_list(y[::2], 1))
    out["cycle_t_ms"] = _clean_list((grid[::2] * 1000.0) if grid is not None else [], 1)
    out["cycles"] = traces
    return out


def flow_curves(res, meta, t, force, heater):
    """Per level statistics, the baseline fit, the heater and a light copy of
    the whole capture."""
    t = np.asarray(t, dtype=float)
    force = np.asarray(force, dtype=float)
    lv = res.levels
    out = {
        "flow": [x.flow for x in lv],
        "feed": _clean_list([x.feed for x in lv]),
        "force_mean": _clean_list([x.force_mean for x in lv], 1),
        "force_std": _clean_list([x.force_std for x in lv], 2),
        "temp_mean": _clean_list([x.temp_mean for x in lv], 2),
        "temp_min": _clean_list([x.temp_min for x in lv], 2),
        "power_mean": _clean_list([x.power_mean for x in lv], 3),
        "model_gap": _clean_list([x.gap_max for x in lv], 1),
        "fit": _clean_list([float(res.fit.eval(x.flow)) for x in lv], 1)
        if res.fit is not None else None,
        "t_start": _clean_list([x.t_start for x in lv], 3),
        "t_end": _clean_list([x.t_end for x in lv], 3),
    }
    if len(t):
        stride = max(1, int(len(t) / 1500))
        out["capture_t"] = _clean_list(t[::stride], 3)
        out["capture_force"] = _clean_list((force[::stride] - res.tare) * res.force_sign, 1)
    h = np.asarray(heater, dtype=float).reshape(-1, 4) if heater is not None else np.zeros((0, 4))
    if len(h):
        stride = max(1, int(len(h) / 1000))
        out["heater_t"] = _clean_list(h[::stride, 0], 2)
        out["heater_temp"] = _clean_list(h[::stride, 1], 2)
        out["heater_power"] = _clean_list(h[::stride, 3], 3)
    return out
