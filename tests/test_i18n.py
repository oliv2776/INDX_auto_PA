"""French and English: one catalogue (web/i18n_en.js) for the page and the
console messages; every French text of the code has its English, with the
same printf placeholders; INDX_AUTO_PA_LANGUAGE switches the messages."""
import ast
import glob
import json
import os
import re
import sys

import pytest

HERE = os.path.dirname(__file__)
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "klipper_extras"))

from fake_klippy import CmdError, FakeConfig, FakeGcmd, FakePrinter  # noqa: E402
import indx_auto_pa  # noqa: E402
from indx_auto_pa.i18n import I18N, T  # noqa: E402

PH = re.compile(r"%[-+ #0]*\d*(?:\.\d+)?[sdfgx%]")


def _catalogue():
    text = open(os.path.join(ROOT, "web", "i18n_en.js"), encoding="utf-8").read()
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def _py_texts():
    """The French literals passed to T() in the Python code."""
    out = []
    files = glob.glob(os.path.join(ROOT, "klipper_extras", "*.py")) + \
        glob.glob(os.path.join(ROOT, "klipper_extras", "indx_auto_pa", "*.py"))
    for f in files:
        for node in ast.walk(ast.parse(open(f, encoding="utf-8").read())):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "T" and node.args \
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                out.append((os.path.basename(f), node.args[0].value))
    return [(f, s) for f, s in out if _words(s)]


def _words(s):
    """Text to translate; bare punctuation (" : ", " ?", " »") is only
    retypeset in English by punct()."""
    return re.search(r"[A-Za-zÀ-ÿ]{2,}", s) is not None


def _js_texts():
    """The French literals passed to tx() in the page."""
    out = []
    for f in ("app.js", "chart.js"):
        src = open(os.path.join(ROOT, "web", f), encoding="utf-8").read()
        for m in re.finditer(r"\btx\('((?:[^'\\]|\\.)*)'\)", src):
            out.append((f, json.loads('"' + m.group(1).replace("\\'", "'").replace('"', '\\"') + '"')))
    return [(f, s) for f, s in out if _words(s)]


def test_every_text_of_the_code_has_its_english():
    cat = _catalogue()
    py, js = _py_texts(), _js_texts()
    assert len(py) > 250 and len(js) > 400
    missing = [(f, s) for f, s in py + js if s.strip() not in cat]
    assert not missing, missing[:10]


def test_estimators_list_matches_the_analysis():
    from indx_auto_pa import analysis
    assert indx_auto_pa.ESTIMATORS == analysis.ESTIMATORS


def test_label_tables_have_their_english():
    from indx_auto_pa import analysis, flow
    cat = _catalogue()
    for label in list(analysis.ESTIMATOR_LABELS.values()) + list(flow.MARKER_LABELS.values()):
        assert label in cat, label


def test_placeholders_match():
    cat = _catalogue()
    bad = [(s, cat[s.strip()]) for _, s in _py_texts()
           if PH.findall(s.strip()) != PH.findall(cat[s.strip()])]
    assert not bad, bad[:5]
    # and the English formats with the arguments of the French
    for _, s in _py_texts():
        if not PH.search(s):
            continue
        args = tuple("x" if p.endswith("s") else 1 for p in PH.findall(s) if p != "%%")
        assert (s % args) is not None and (cat[s.strip()] % args) is not None


def test_english_is_english():
    cat = _catalogue()
    french = re.compile(r"\b(le|la|les|du|des|une|avec|pour|dans|sans|est|pas)\b")
    # outside commands, units, file names and HTML
    leftover = [v for v in cat.values() if not v.startswith("<style") and french.search(re.sub(r"<[^>]+>|\[[^\]]*\]", "", v))]
    assert not leftover, leftover[:10]


def _setup(tmp_path, lang=None):
    printer = FakePrinter(str(tmp_path), dict(k_true=0.04, seed=3), 0)
    values = {"language": lang} if lang else {}
    mod = indx_auto_pa.load_config(FakeConfig(printer, values) if values else FakeConfig(printer))
    printer.handlers["klippy:ready"]()
    return printer, mod


def test_language_command_switches_the_messages(tmp_path):
    printer, mod = _setup(tmp_path)
    assert I18N.language() == "fr"
    assert mod.get_status(0)["language"] == "fr"
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {}))
    assert "aucun profil" in printer.gcode.responses[-1]

    mod.cmd_INDX_AUTO_PA_LANGUAGE(FakeGcmd(printer, {"LANG": "EN"}))
    assert printer.gcode.responses[-1] == "INDX_AUTO_PA: messages in English"
    saved = json.load(open(os.path.join(str(tmp_path), "indx_auto_pa", "settings.json")))
    assert saved == {"language": "en"}
    assert mod.get_status(0)["language"] == "en"
    mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {}))
    assert printer.gcode.responses[-1].startswith("INDX_AUTO_PA: no profile.")
    with pytest.raises(CmdError) as e:
        mod.cmd_INDX_AUTO_PA_PROFILE(FakeGcmd(printer, {"NAME": "nope", "DELETE": "1"}))
    assert "no profile NOPE" in str(e.value)

    mod.cmd_INDX_AUTO_PA_LANGUAGE(FakeGcmd(printer, {}))
    assert "en" in printer.gcode.responses[-1]
    with pytest.raises(CmdError):
        mod.cmd_INDX_AUTO_PA_LANGUAGE(FakeGcmd(printer, {"LANG": "de"}))
    mod.cmd_INDX_AUTO_PA_LANGUAGE(FakeGcmd(printer, {"LANG": "fr"}))
    assert T("INDX_AUTO_PA : profil") == "INDX_AUTO_PA : profil"


def test_language_option_and_spaces(tmp_path):
    printer, mod = _setup(tmp_path, "en")
    try:
        assert I18N.language() == "en"
        assert T("INDX_AUTO_PA : profil") == "INDX_AUTO_PA: profile"
        # spaces around the text are kept
        assert T("  Mesuré\n") == "  Measured\n"
        assert T("un texte inconnu") == "un texte inconnu"
        assert T(None) is None
        # French typography in pieces of text
        assert T(" : ") == ": " and T("profil « x »") == "profil \u201cx\u201d"
    finally:
        I18N.setup(printer, "fr")
        assert I18N.language() == "fr"


def test_settings_file_wins_over_the_option(tmp_path):
    os.makedirs(os.path.join(str(tmp_path), "indx_auto_pa"))
    with open(os.path.join(str(tmp_path), "indx_auto_pa", "settings.json"), "w") as f:
        json.dump({"language": "fr"}, f)
    printer, mod = _setup(tmp_path, "en")
    try:
        assert I18N.language() == "fr"
    finally:
        I18N.setup(printer, "fr")
