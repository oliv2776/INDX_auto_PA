import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "klipper_extras"))

import indx_eddy_check as ec  # noqa: E402


def _steps(fn, start=0.3, noise=0.0, seed=1):
    rnd = random.Random(seed)
    out = []
    for i in range(101):
        z = start + i * 0.04
        out.append((z, [fn(z) + rnd.gauss(0, noise) for _ in range(12)]))
    return out


def good(z):
    # closer = higher frequency, flattening with distance
    return 3.0e6 + 4.0e4 / (z + 0.8)


def test_clean_signal_passes():
    res = ec.analyse(_steps(good))
    assert not res["bad"] and not res["missing"]
    assert "augmente à chaque pas" in ec.verdict(res, 0.3)


def test_touching_nozzle_is_at_the_bottom():
    res = ec.analyse(_steps(lambda z: good(max(z, 0.45))))
    assert res["bad"] and all(r["z"] < 0.8 for r in res["bad"])
    assert "touche" in ec.verdict(res, 0.3)


def test_weak_far_signal_is_at_the_top():
    # far from the bed the step change falls under the noise
    res = ec.analyse(_steps(lambda z: 3.0e6 + 4.0e4 / (z + 0.8) ** 4, noise=40.0))
    assert res["bad"] and all(r["z"] > 1.8 for r in res["bad"])
    assert "trop faible" in ec.verdict(res, 0.3)


def test_noisy_everywhere():
    res = ec.analyse(_steps(good, noise=3000.0, seed=3))
    assert len(res["bad"]) > 10
    assert "bruitée partout" in ec.verdict(res, 0.3)


def test_missing_data():
    steps = _steps(good)
    steps[50] = (steps[50][0], [])
    res = ec.analyse(steps)
    assert res["missing"]
    assert "sans mesure" in ec.verdict(res, 0.3)


def test_one_off_jump_is_not_a_weak_signal():
    # strong signal, but the reading jumps for two steps (as on the printer)
    def f(z):
        base = good(z)
        return base + (1500.0 if 3.77 < z < 3.83 else 0.0)
    res = ec.analyse(_steps(f, noise=12.0))
    assert res["bad"] and all(3.7 < r["z"] < 3.9 for r in res["bad"])
    v = ec.verdict(res, 0.3)
    assert "perturbation passagère" in v and "trop faible" not in v


def test_retake_and_merge_fix_a_jump():
    def jumped(z):
        return good(z) + (1500.0 if 3.40 < z < 3.44 else 0.0)
    steps = _steps(jumped, noise=12.0)
    res = ec.analyse(steps)
    again = ec.retake_heights(res)
    assert again and all(3.3 < z < 3.6 for z in again)
    clean = [(z, [good(z)] * 12) for z in again]
    res2 = ec.analyse(ec.merge(steps, clean))
    assert not res2["bad"]


def test_calibration_text_is_kalicos_format():
    rows = ec.analyse(_steps(good))["rows"]
    text = ec.calibration_text(rows)
    pairs = [p.strip() for p in text.split(",")]
    assert len(pairs) == len(rows)
    z, f = map(float, pairs[0].split(":"))
    assert abs(z - 0.3) < 1e-6 and abs(f - good(0.3)) < 1.0
    assert text.startswith("\n") and text.count("\n") == (len(rows) + 2) // 3


class _Gcmd:
    def __init__(self, params):
        self.params = params
        self.out = []

    def get(self, k, default=None):
        return self.params.get(k, default)

    def get_float(self, k, default=None, **kw):
        return float(self.params.get(k, default))  # default: the command's own

    def get_int(self, k, default=None, **kw):
        return int(self.params.get(k, default))

    def respond_info(self, msg):
        self.out.append(msg)

    def error(self, msg):
        return RuntimeError(msg)


def test_save_retakes_and_stores(tmp_path):
    class Cal:
        loaded = None

        class pprobe:
            @staticmethod
            def get_offsets():
                return (0.0, -34.472, 1.0)

        def load_calibration(self, cal):
            Cal.loaded = cal

    class Eddy:
        calibration = Cal()

        def add_client(self, cb):
            pass

    class Th:
        pos = [175.0, 175.0, 10.0, 0.0]

        def get_status(self, now):
            return {"homed_axes": "xyz"}

        def get_position(self):
            return list(self.pos)

        def manual_move(self, pos, speed):
            self.pos = list(pos)

    class ConfigFile:
        saved = {}

        def set(self, section, key, value):
            ConfigFile.saved[(section, key)] = value

    class Reactor:
        def monotonic(self):
            return 0.0

    class Gcode:
        def register_command(self, *a, **k):
            pass

    objs = {"toolhead": Th(), "probe_eddy_current scanner": Eddy(),
            "configfile": ConfigFile(), "gcode": Gcode()}

    class Printer:
        def lookup_object(self, name, default=None):
            return objs.get(name, default)

        def get_reactor(self):
            return Reactor()

        def get_start_args(self):
            return {"config_file": str(tmp_path / "printer.cfg")}

    class Config:
        def get_printer(self):
            return Printer()

    mod = ec.load_config(Config())
    calls = []

    def fake_sample(eddy, base, speed, offsets=None):
        calls.append(offsets)
        if offsets is None:
            return [(z, [good(z) + (1500.0 if 3.40 < z < 3.44 else 0.0)] * 12)
                    for z in (base[2] + i * 0.04 for i in range(101))]
        return [(base[2] + o, [good(base[2] + o)] * 12) for o in offsets]
    mod._sample = fake_sample
    g = _Gcmd({"CHIP": "scanner", "SAVE": "1"})
    mod.cmd_INDX_EDDY_CHECK(g)
    out = "\n".join(g.out)
    assert len(calls) == 2 and calls[1]
    assert "tous bons maintenant" in out and "enregistrée" in out
    assert ("probe_eddy_current scanner", "calibrate") in ConfigFile.saved
    assert Cal.loaded and abs(Cal.loaded[0][0] - 0.2) < 1e-6
    # the scanner, not the nozzle, over X/Y
    assert objs["toolhead"].pos[1] != 175.0
