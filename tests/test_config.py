"""The example configs parse, and the INDX extension section follows the
rules of the INDX Suite's [indx_extension] parser (checked here by hand)."""
import ast
import configparser
import os

ROOT = os.path.join(os.path.dirname(__file__), "..")


def _read(name):
    cp = configparser.RawConfigParser(strict=False, inline_comment_prefixes=(";", "#"))
    cp.read(os.path.join(ROOT, "config", name), encoding="utf-8")
    return cp


def test_main_config_options_are_known():
    cp = _read("indx_auto_pa.cfg")
    src = open(os.path.join(ROOT, "klipper_extras", "indx_auto_pa", "__init__.py")).read()
    assert cp.has_section("indx_auto_pa")
    assert cp.get("gcode_macro AUTO_PA", "gcode").strip() == "INDX_AUTO_PA {rawparams}"
    assert cp.get("gcode_macro MAX_FLOW", "gcode").strip() == "INDX_MAX_FLOW {rawparams}"
    # every option documented (commented) in the file is one the module reads
    text = open(os.path.join(ROOT, "config", "indx_auto_pa.cfg"), encoding="utf-8").read()
    for line in text.splitlines():
        if line.startswith("#") and ":" in line and " " not in line.split(":")[0]:
            opt = line[1:].split(":")[0]
            assert '"%s"' % opt in src, opt


def test_suite_extension_settings():
    cp = _read("indx_auto_pa_suite.cfg")
    ext = "indx_extension indx_auto_pa"
    assert cp.get(ext, "version") and cp.getint(ext, "api") == 1
    macro = "gcode_macro " + cp.get(ext, "settings_macro").strip()
    assert cp.has_section(macro)
    src = open(os.path.join(ROOT, "klipper_extras", "indx_auto_pa", "__init__.py")).read()
    opts = [o for o in cp.options(ext) if o.startswith("setting_")]
    assert len(opts) == 8
    for opt in opts:
        var = opt[len("setting_"):]
        raw = cp.get(macro, "variable_" + var)
        default = ast.literal_eval(raw)
        parts = [p.strip() for p in cp.get(ext, opt).split("|")]
        assert len(parts) >= 5 and parts[0]
        assert "#" not in cp.get(ext, opt) and ";" not in cp.get(ext, opt)
        typ, lo, hi = parts[1], float(parts[2]), float(parts[3])
        assert typ in ("number", "int", "percent")
        assert lo <= hi
        x = default * 100.0 if typ == "percent" else default
        assert lo <= x <= hi, (var, default)
        if typ == "int":
            assert isinstance(default, int)
        # the module reads it
        assert '_setting("%s"' % var in src, var


def _read_raw(name):
    cp = configparser.RawConfigParser(strict=False)
    cp.read(os.path.join(ROOT, "config", name), encoding="utf-8")
    return cp


import pytest  # noqa: E402


@pytest.mark.parametrize("name", ["indx_auto_pa.cfg", "indx_auto_pa_suite.cfg", "indx_heatsink_speed.cfg"])
def test_no_value_cut_by_an_inline_comment(name):
    """Klipper cuts a value at ' ;' or ' #': nothing we ship may contain one."""
    cut, raw = _read(name), _read_raw(name)
    for sec in raw.sections():
        for opt in raw.options(sec):
            assert cut.get(sec, opt).strip() == raw.get(sec, opt).strip(), (sec, opt)


@pytest.mark.parametrize("name", ["indx_auto_pa.cfg", "indx_auto_pa_suite.cfg"])
def test_macros_compile_and_render_like_klipper(name):
    jinja2 = pytest.importorskip("jinja2")
    import ast as _ast
    env = jinja2.Environment("{%", "%}", "{", "}")
    cp = _read(name)
    for sec in cp.sections():
        if not sec.startswith("gcode_macro "):
            continue
        tpl = env.from_string(cp.get(sec, "gcode"))
        ctx = {o[len("variable_"):]: _ast.literal_eval(cp.get(sec, o))
               for o in cp.options(sec) if o.startswith("variable_")}
        said = []
        ctx.update(rawparams="TEMP=215", params={}, action_respond_info=lambda m: said.append(m) or "")
        out = tpl.render(ctx)
        assert out.strip() or said, sec
