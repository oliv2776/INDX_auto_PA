# INDX auto PA - flow ratio test print (the blocks of OrcaSlicer's test)
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# A row of flat blocks, each printed with its own flow ratio; the one with
# the smoothest top surface gives the filament's flow ratio. The G-code is
# made here rather than in Orca, with Orca's own extrusion rule (checked
# against Orca 2.5 files: E per mm = (w - h (1 - pi/4)) h / filament area x
# flow ratio), Orca's line widths, speeds and start G-code read from the
# last Orca file sent to the printer, and the profile's measurements
# (temperature, K, max flow, retraction). The value picked is therefore the
# one to put in Orca's filament profile (with Orca's print flow ratio at 1).
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
import math
import re

from . import slicer
from .i18n import T

BLOCK = 28.0          # block side (mm)
GAP = 7.0             # between blocks (mm)
PER_ROW = 6
LAYERS = 5            # first layer, 3 solid layers, the top surface
TAB = 6.0             # orientation tab on block 1 (mm)
INFILL_OVERLAP = 0.15
DEFAULT_BED = {"PLA": 60, "PETG": 80, "PCTG": 80, "ABS": 105, "ASA": 105, "HIPS": 100,
               "PC": 110, "PA": 100, "TPU": 45, "PP": 90, "PET": 80}
DEFAULT_FAN = {"PLA": 1.0, "PETG": 0.4, "PCTG": 0.4, "TPU": 0.5, "PET": 0.4}
PLATES = {"High Temp Plate": "hot_plate_temp", "Engineering Plate": "eng_plate_temp",
          "Textured PEI Plate": "textured_plate_temp", "Cool Plate": "cool_plate_temp",
          "Smooth PEI Plate": "hot_plate_temp", "Supertack Plate": "supertack_plate_temp"}


def cross(w, h):
    """Orca's extrusion cross-section (mm^2): a rectangle with round sides."""
    return (w - h * (1.0 - math.pi / 4.0)) * h


def spacing(w, h):
    """Distance between neighbouring lines of width w."""
    return w - h * (1.0 - math.pi / 4.0)


def nozzle_widths(nozzle):
    """Orca's default line widths and layer heights for a nozzle (its 0.4 mm
    process: 0.42 lines, 0.5 first layer, 0.2 layers, scaled), as G-code
    settings."""
    n = float(nozzle)
    lw = round(1.05 * n, 3)
    out = {k: [str(lw)] for k in ("line_width", "outer_wall_line_width", "inner_wall_line_width",
                                  "internal_solid_infill_line_width", "top_surface_line_width")}
    out["initial_layer_line_width"] = [str(round(1.25 * n, 3))]
    out["layer_height"] = [str(round(0.5 * n, 3))]
    out["initial_layer_print_height"] = [str(round(0.5 * n, 3))]
    out["nozzle_diameter"] = [str(n)]
    return out


def ratios(center, step, count):
    """count ratios around center (count odd: center in the middle)."""
    count = max(3, min(15, int(count)))
    first = center - step * (count - 1) / 2.0
    return [round(first + i * step, 4) for i in range(count)]


# -- Orca settings ---------------------------------------------------------
def material_key(material):
    m = re.split(r"[_\-+ ]", str(material or "").upper())[0]
    for k in sorted(DEFAULT_BED, key=len, reverse=True):
        if m.startswith(k):
            return k
    return m


def bed_temp(settings, material, profile=None):
    """Bed temperature: the Orca file's plate temperature when it was sliced
    for the same material, else the middle of the brand's range, else a
    default for the material. -> (first layer, other layers, where from)"""
    ftype = slicer.value(settings, "filament_type")
    if settings and slicer.same_material(material, ftype) and ftype:
        plate = PLATES.get(slicer.value(settings, "curr_bed_type") or "", "hot_plate_temp")
        first = slicer.number(settings, plate + "_initial_layer")
        other = slicer.number(settings, plate)
        if first or other:
            return first or other, other or first, T("fichier Orca (%s)") % (slicer.value(settings, "curr_bed_type") or plate)
    br = (profile or {}).get("brand") or {}
    if br.get("bed_min") is not None and br.get("bed_max") is not None:
        t = round((float(br["bed_min"]) + float(br["bed_max"])) / 2.0)
        return t, t, T("plage du fabricant")
    t = DEFAULT_BED.get(material_key(material))
    if t:
        return t, t, T("valeur par défaut du matériau")
    return None, None, None


def bed_area(settings, fallback=None):
    """(xmin, ymin, xmax, ymax) of the printable area."""
    raw = slicer.value(settings, "printable_area") or ""
    pts = []
    for pair in str(raw).split(","):
        m = re.match(r"^\s*(-?[0-9.]+)x(-?[0-9.]+)\s*$", pair)
        if m:
            pts.append((float(m.group(1)), float(m.group(2))))
    if len(pts) >= 3:
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)
    return fallback


# -- Orca's start / end G-code placeholders ----------------------------------
_TOKEN = re.compile(r"\{(if|elsif|else|endif)\b([^}]*)\}|\{([^{}]*)\}|\[([a-z_][a-z0-9_]*?)(?:_(\d+))?\]")


class TemplateError(ValueError):
    pass


def _fmt(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return ("%.4f" % v).rstrip("0").rstrip(".") if abs(v - round(v)) > 1e-9 else str(int(round(v)))
    return str(v)


def _lookup(expr, variables):
    """var, var[3], var[initial_tool] -> value; TemplateError otherwise."""
    m = re.match(r"^\s*([a-z_][a-z0-9_]*)\s*(?:\[\s*([a-z_0-9]+)\s*\])?\s*$", expr)
    if not m:
        raise TemplateError(expr)
    name, idx = m.group(1), m.group(2)
    if name not in variables:
        raise TemplateError(expr)
    v = variables[name]
    if idx is None:
        return v[0] if isinstance(v, list) else v
    if not idx.isdigit():
        iv = variables.get(idx)
        iv = iv[0] if isinstance(iv, list) else iv
        try:
            idx = int(float(iv))
        except (TypeError, ValueError):
            raise TemplateError(expr)
    idx = int(idx)
    if isinstance(v, list):
        return v[idx] if idx < len(v) else v[0]
    return v


def _truth(cond, variables):
    """var, var[i], !var, a == b, a != b (b a literal or a variable)."""
    c = cond.strip()
    neg = c.startswith("!") or c.startswith("not ")
    if neg:
        c = c[1:] if c.startswith("!") else c[4:]
    m = re.match(r"^(.+?)\s*(==|!=)\s*(.+)$", c)
    if m:
        a = _fmt(_lookup(m.group(1), variables))
        rhs = m.group(3).strip()
        if rhs[:1] in "\"'":
            b = rhs.strip("\"'")
        else:
            try:
                b = _fmt(_lookup(rhs, variables))
            except TemplateError:
                b = rhs
        try:
            res = float(a) == float(b)
        except ValueError:
            res = a == b
        if m.group(2) == "!=":
            res = not res
    else:
        v = _lookup(c, variables)
        res = v not in (False, 0, "0", "", "false", None)
    return not res if neg else res


def render(template, variables):
    """Orca's placeholders in a custom G-code: [var], [var_0], {var},
    {var[i]}, {if ...}{elsif ...}{else}{endif}. Anything else raises
    TemplateError (an expression this small renderer does not know)."""
    out = []
    stack = []            # [active of the parent, branch taken, active now]
    active = True
    pos = 0
    for m in _TOKEN.finditer(template):
        if active:
            out.append(template[pos:m.start()])
        pos = m.end()
        kw = m.group(1)
        if kw == "if":
            parent = active
            taken = parent and _truth(m.group(2), variables)
            stack.append([parent, taken])
            active = taken
        elif kw == "elsif":
            if not stack:
                raise TemplateError("{elsif}")
            parent, taken = stack[-1]
            now = parent and not taken and _truth(m.group(2), variables)
            stack[-1][1] = taken or now
            active = now
        elif kw == "else":
            if not stack:
                raise TemplateError("{else}")
            parent, taken = stack[-1]
            active = parent and not taken
            stack[-1][1] = True
        elif kw == "endif":
            if not stack:
                raise TemplateError("{endif}")
            active = stack.pop()[0]
        elif active:
            if m.group(3) is not None:
                out.append(_fmt(_lookup(m.group(3), variables)))
            else:
                # [var] / [var_0]: Orca's legacy form; an unknown name in
                # brackets is plain text
                name = m.group(4) + ("_" + m.group(5) if m.group(5) and m.group(4) + "_" + m.group(5) in variables else "")
                idx = m.group(5) if m.group(5) and name == m.group(4) else None
                if name not in variables:
                    out.append(m.group(0))
                else:
                    out.append(_fmt(_lookup(name + ("[%s]" % idx if idx else ""), variables)))
    if stack:
        raise TemplateError("{if} " + T("sans {endif}"))
    if active:
        out.append(template[pos:])
    return "".join(out)


def variables(settings, over):
    """Orca's variables from a G-code's settings, with the test's values."""
    v = {}
    for k, vals in (settings or {}).items():
        v[k] = list(vals)
    v.update({"initial_tool": 0, "initial_extruder": 0, "current_extruder": 0,
              "is_extruder_used": [True] + [False] * 15, "plate_name": "flow_ratio"})
    v.update(over)
    return v


# -- geometry -------------------------------------------------------------
def layout(n, area, size=BLOCK, gap=GAP, per_row=PER_ROW):
    """Block origins (lower-left corners), centred on the bed, block 1 at the
    front left, left to right then the next row towards the back."""
    xmin, ymin, xmax, ymax = area
    cols = min(n, per_row)
    rows = int(math.ceil(n / float(per_row)))
    w = cols * size + (cols - 1) * gap
    hgt = rows * size + (rows - 1) * gap
    x0 = (xmin + xmax) / 2.0 - w / 2.0
    y0 = (ymin + ymax) / 2.0 - hgt / 2.0
    if w > xmax - xmin - 20 or hgt > ymax - ymin - 20:
        raise ValueError(T("les blocs ne tiennent pas sur le plateau"))
    out = []
    for i in range(n):
        r, c = divmod(i, per_row)
        out.append((round(x0 + c * (size + gap), 3), round(y0 + r * (size + gap), 3)))
    return out


def hatch(x0, y0, x1, y1, step, sign):
    """45 deg lines (sign +1: x - y = c, sign -1: x + y = c) filling the
    rectangle, step apart, alternate directions. -> [((xa, ya), (xb, yb))]"""
    segs = []
    if sign > 0:
        cmin, cmax = x0 - y1, x1 - y0
    else:
        cmin, cmax = x0 + y0, x1 + y1
    d = step * math.sqrt(2.0)            # c step for a line distance of step
    c = cmin + d / 2.0
    flip = False
    while c < cmax:
        if sign > 0:
            lo, hi = max(x0, y0 + c), min(x1, y1 + c)
            a, b = (lo, lo - c), (hi, hi - c)
        else:
            lo, hi = max(x0, c - y1), min(x1, c - y0)
            a, b = (lo, c - lo), (hi, c - hi)
        if (hi - lo) * math.sqrt(2.0) > 0.8:     # corner crumbs: left out, as Orca does
            segs.append((b, a) if flip else (a, b))
            flip = not flip
        c += d
    return segs


# -- G-code ---------------------------------------------------------------
class Writer:
    def __init__(self, filament_area, retract, retract_speed, hop, travel_speed):
        self.lines = []
        self.area = filament_area
        self.retract = retract
        self.rspeed = retract_speed
        self.hop = hop
        self.travel = travel_speed
        self.x = self.y = None
        self.z = 0.0
        self.e_total = 0.0
        self.time = 0.0
        self.retracted = False

    def add(self, *lines):
        self.lines.extend(lines)

    def _xy(self, x, y):
        return "X%.3f Y%.3f" % (x, y)

    def travel_to(self, x, y, lift=True):
        if self.x is not None and math.hypot(x - self.x, y - self.y) < 1e-4:
            return
        far = self.x is None or math.hypot(x - self.x, y - self.y) > 2.0
        if far and lift and self.retract > 0 and not self.retracted:
            self.add("G1 E-%.3f F%d" % (self.retract, self.rspeed * 60))
            self.retracted = True
        if far and lift and self.hop > 0:
            self.add("G1 Z%.3f F%d" % (self.z + self.hop, 600 * 20))
        self.add("G1 %s F%d" % (self._xy(x, y), self.travel * 60))
        if far and lift and self.hop > 0:
            self.add("G1 Z%.3f F%d" % (self.z, 600 * 20))
        if self.x is not None:
            self.time += math.hypot(x - self.x, y - self.y) / self.travel
        self.x, self.y = x, y

    def extrude_to(self, x, y, w, h, ratio, speed):
        if self.retracted:
            self.add("G1 E%.3f F%d" % (self.retract, self.rspeed * 60))
            self.retracted = False
        length = math.hypot(x - self.x, y - self.y)
        e = length * cross(w, h) / self.area * ratio
        self.add("G1 %s E%.5f F%d" % (self._xy(x, y), e, speed * 60))
        self.e_total += e
        self.time += length / speed
        self.x, self.y = x, y

    def loop(self, x0, y0, x1, y1, w, h, ratio, speed):
        self.travel_to(x0, y0)
        for (x, y) in ((x1, y0), (x1, y1), (x0, y1), (x0, y0)):
            self.extrude_to(x, y, w, h, ratio, speed)


def generate(cfg):
    """The test G-code. cfg keys: name, material, temp, bed, bed_other,
    ratios, k, retract, retract_speed, max_vol, settings, start, end, area,
    fan. -> {'gcode': text, 'blocks': [...], 'start': first line, ...}"""
    s = cfg.get("settings") or {}

    def num(key, default):
        v = slicer.number(s, key)
        return v if v else default

    h1 = num("initial_layer_print_height", 0.2)
    h = num("layer_height", 0.2)
    lw = num("line_width", 0.42)
    w1 = num("initial_layer_line_width", 0.5)
    w_out = num("outer_wall_line_width", lw)
    w_in = num("inner_wall_line_width", lw)
    w_solid = num("internal_solid_infill_line_width", lw)
    w_top = num("top_surface_line_width", lw)
    v1 = num("initial_layer_speed", 40)
    v_out = num("outer_wall_speed", 120)
    v_in = num("inner_wall_speed", 200)
    v_solid = num("internal_solid_infill_speed", 150)
    v_top = num("top_surface_speed", 100)
    v_travel = num("travel_speed", 300)
    a1 = num("initial_layer_acceleration", 500)
    a_top = num("top_surface_acceleration", 2000)
    a_out = num("outer_wall_acceleration", 2000)
    a_def = num("default_acceleration", 3000)
    diam = num("filament_diameter", 1.75)
    hop = num("z_hop", 0.2)
    fil_area = math.pi * (diam / 2.0) ** 2
    max_vol = cfg.get("max_vol") or num("filament_max_volumetric_speed", 15)

    def capped(v, w, hh):
        return max(5.0, min(v, max_vol / cross(w, hh)))

    rlist = cfg["ratios"]
    area = cfg["area"]
    origins = layout(len(rlist), area)
    retract = cfg.get("retract")
    if retract is None:
        retract = num("retraction_length", 0.8)
    rspeed = cfg.get("retract_speed") or num("retraction_speed", 35)
    wr = Writer(fil_area, retract, rspeed, hop, v_travel)
    name, temp, bed = cfg["name"], cfg["temp"], cfg["bed"]
    height = h1 + (LAYERS - 1) * h
    names = ["FR_%s_%d" % (re.sub(r"[^A-Za-z0-9]", "", name)[:20], i + 1) for i in range(len(rlist))]

    # start: the objects first (adaptive mesh), then the printer's start
    for i, (bx, by) in enumerate(origins):
        x1, y1 = bx + BLOCK, by + BLOCK
        poly = [[bx, by], [x1, by], [x1, y1], [bx, y1], [bx, by]]
        if i == 0:
            poly = [[bx - TAB, by], [x1, by], [x1, y1], [bx, y1], [bx, by + TAB], [bx - TAB, by + TAB], [bx - TAB, by]]
        wr.add("EXCLUDE_OBJECT_DEFINE NAME=%s CENTER=%.3f,%.3f POLYGON=%s" % (
            names[i], bx + BLOCK / 2.0, by + BLOCK / 2.0,
            "[" + ",".join("[%.3f,%.3f]" % (p[0], p[1]) for p in poly) + "]"))
    wr.add(";TYPE:Custom")
    start_lines = [ln for ln in cfg["start"].splitlines()
                   if not ln.strip().upper().startswith("INDX_AUTO_PA_CHECK")]
    wr.add(*start_lines)
    wr.add("G90", "G21", "M83 ; relative extrusion")
    if cfg.get("k") is not None:
        wr.add("SET_PRESSURE_ADVANCE ADVANCE=%.4f" % cfg["k"])
    wr.add("M106 S0")
    fan = cfg.get("fan") or 0.0
    zs = [h1] + [round(h1 + i * h, 3) for i in range(1, LAYERS)]
    for li, z in enumerate(zs):
        first, top = li == 0, li == LAYERS - 1
        hh = h1 if first else h
        wr.add(";LAYER_CHANGE", ";Z:%.3f" % z, ";HEIGHT:%.3f" % hh,
               "SET_PRINT_STATS_INFO CURRENT_LAYER=%d" % (li + 1))
        if li == 1 and fan > 0:
            wr.add("M106 S%d" % round(255 * fan))
        if li == 1 and cfg.get("bed_other") and cfg["bed_other"] != bed:
            wr.add("M140 S%d" % round(cfg["bed_other"]))
        if wr.x is not None and wr.retract > 0 and not wr.retracted:
            wr.add("G1 E-%.3f F%d" % (wr.retract, wr.rspeed * 60))
            wr.retracted = True
        wr.z = z
        wr.add("G1 Z%.3f F%d" % (z, 600 * 20))
        wo, wi = (w1, w1) if first else (w_out, w_in)
        wf = w1 if first else (w_top if top else w_solid)
        vo = v1 if first else v_out
        vi = v1 if first else v_in
        vf = v1 if first else (v_top if top else v_solid)
        order = range(len(origins)) if li % 2 == 0 else reversed(range(len(origins)))
        for i in order:
            bx, by = origins[i]
            r = rlist[i]
            wr.add("EXCLUDE_OBJECT_START NAME=%s" % names[i])
            # walls: inner then outer (Orca's default order)
            io = wo / 2.0
            ii = io + (spacing(wo, hh) + spacing(wi, hh)) / 2.0
            wr.add("SET_VELOCITY_LIMIT ACCEL=%d" % (a1 if first else a_def), ";TYPE:Inner wall", ";WIDTH:%.3f" % wi)
            wr.loop(bx + ii, by + ii, bx + BLOCK - ii, by + BLOCK - ii, wi, hh, r, capped(vi, wi, hh))
            wr.add("SET_VELOCITY_LIMIT ACCEL=%d" % (a1 if first else a_out), ";TYPE:Outer wall", ";WIDTH:%.3f" % wo)
            wr.loop(bx + io, by + io, bx + BLOCK - io, by + BLOCK - io, wo, hh, r, capped(vo, wo, hh))
            if i == 0:
                # the orientation tab of block 1 (front left), solid, joined
                # to the block's outer wall
                t0x, t0y = bx - TAB + io, by + io
                wr.loop(t0x, t0y, bx + io, by + TAB - io, wo, hh, r, capped(vo, wo, hh))
                ti = io + spacing(wo, hh) / 2.0 + spacing(wo, hh) / 2.0 - INFILL_OVERLAP * spacing(wo, hh)
                for (a, b) in hatch(bx - TAB + ti, by + ti, bx + io - spacing(wo, hh) / 2.0, by + TAB - ti,
                                    spacing(wo, hh), 1 if li % 2 == 0 else -1):
                    wr.travel_to(a[0], a[1], lift=False)
                    wr.extrude_to(b[0], b[1], wo, hh, r, capped(vo, wo, hh))
            # solid fill: +45 / -45 by layer, the top surface in one direction
            fi = ii + spacing(wi, hh) / 2.0 + spacing(wf, hh) / 2.0 - INFILL_OVERLAP * spacing(wf, hh)
            kind = "Top surface" if top else ("Bottom surface" if first else "Internal solid infill")
            wr.add("SET_VELOCITY_LIMIT ACCEL=%d" % (a1 if first else (a_top if top else a_def)),
                   ";TYPE:%s" % kind, ";WIDTH:%.3f" % wf)
            sign = 1 if li % 2 == 0 else -1
            for (a, b) in hatch(bx + fi, by + fi, bx + BLOCK - fi, by + BLOCK - fi, spacing(wf, hh), sign):
                wr.travel_to(a[0], a[1], lift=False)
                wr.extrude_to(b[0], b[1], wf, hh, r, capped(vf, wf, hh))
            wr.add("EXCLUDE_OBJECT_END NAME=%s" % names[i])
    wr.add("M106 S0", ";TYPE:Custom")
    wr.add(*[ln for ln in (cfg.get("end") or "").splitlines()])
    # whatever the end G-code does, the heaters end off (nozzles and bed)
    wr.add("TURN_OFF_HEATERS")
    header = [
        "; generated by INDX auto PA (flow ratio test)",
        "; filament: %s, %s, %.0f C, bed %.0f C" % (name, cfg.get("material") or "", temp, bed),
        "; flow ratios: %s" % ", ".join("%d=%.3f" % (i + 1, r) for i, r in enumerate(rlist)),
        "; block 1 has the tab, at the front left; then left to right, row by row towards the back",
        "; line widths %.2f / %.2f (top), layer %.2f, filament %.2f mm" % (w_solid, w_top, h, diam),
        "; estimated printing time (normal mode) = %dm %ds" % divmod(int(wr.time), 60),
        "; filament used [mm] = %.1f" % wr.e_total,
        "; max_z_height: %.2f" % height,
        "SET_PRINT_STATS_INFO TOTAL_LAYER=%d" % LAYERS,
        "",
    ]
    text = "\n".join(header + wr.lines) + "\n"
    return {"gcode": text, "names": names,
            "blocks": [{"n": i + 1, "ratio": rlist[i], "x": origins[i][0], "y": origins[i][1], "size": BLOCK}
                       for i in range(len(rlist))],
            "area": list(area), "time_s": round(wr.time), "filament_mm": round(wr.e_total, 1),
            "widths": {"solid": w_solid, "top": w_top, "first": w1, "layer": h, "first_layer": h1},
            "start": next((ln for ln in start_lines if ln.strip() and not ln.strip().startswith(";")), "")}
