# INDX auto PA - language of the console messages and reports
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# The messages are written in French in the code and wrapped in T(). In
# English, T() returns the translation from web/i18n_en.js, the same
# catalogue the web page uses (one file for both). The language is kept in
# <config>/indx_auto_pa/settings.json, so every plugin of this repository,
# the web page's FR/EN button and INDX_AUTO_PA_LANGUAGE share it; without
# that file, [indx_auto_pa] language: (default fr).
#
# Loaded by file path from the repository (the plugins are symlinks to it),
# under one module name, so all plugins share one state.
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
import importlib.util
import json
import logging
import os
import re
import sys
import time

MODULE = "indx_auto_pa_i18n"
LANGS = ("fr", "en")
_HERE = os.path.dirname(os.path.realpath(__file__))
CATALOGUE = os.path.join(_HERE, "..", "web", "i18n_en.js")

_cat = None
_state = {"settings": None, "default": "fr", "lang": None, "checked": 0.0, "mtime": None}


def catalogue():
    """{French: English}, read once from web/i18n_en.js (a JS assignment of
    a JSON object)."""
    global _cat
    if _cat is None:
        try:
            text = open(CATALOGUE, encoding="utf-8").read()
            _cat = json.loads(text[text.index("{"):text.rindex("}") + 1])
        except (OSError, ValueError):
            logging.exception("indx_i18n: no English catalogue at %s", CATALOGUE)
            _cat = {}
    return _cat


def setup(printer, default=None):
    """Where settings.json is (the config folder of this printer), and the
    language to use without it."""
    if default in LANGS:
        _state["default"] = default
    try:
        config_file = printer.get_start_args().get("config_file", "")
    except Exception:
        config_file = ""
    if config_file:
        folder = os.path.dirname(os.path.expanduser(config_file)) or "."
        _state["settings"] = os.path.join(folder, "indx_auto_pa", "settings.json")
    _state["checked"] = 0.0


def language():
    """'fr' or 'en': settings.json when it says, else the default. Read at
    most once a second (T() is called for each message)."""
    now = time.monotonic()
    if _state["lang"] is not None and now - _state["checked"] < 1.0:
        return _state["lang"]
    _state["checked"] = now
    lang = _state["default"]
    path = _state["settings"]
    if path:
        try:
            with open(path, encoding="utf-8") as f:
                v = json.load(f).get("language")
            if v in LANGS:
                lang = v
        except (OSError, ValueError, AttributeError):
            pass
    _state["lang"] = lang
    return lang


def set_language(lang):
    if lang not in LANGS:
        raise ValueError(lang)
    path = _state["settings"]
    if not path:
        raise ValueError("no config folder")
    data = {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data["language"] = lang
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)
    _state["lang"] = lang
    _state["checked"] = time.monotonic()


def T(text):
    """The French text, or its English translation in English."""
    if language() != "en" or not isinstance(text, str):
        return text
    cat = catalogue()
    if text in cat:
        return punct(cat[text])
    core = text.strip()
    if not core or core not in cat:
        return punct(text)
    start = text.index(core)
    return punct(text[:start] + cat[core] + text[start + len(core):])


_SPACE_PUNCT = re.compile("[ \u00a0\u202f]([:;!?])(?=\\s|$)")


def punct(text):
    """French typography left in a piece of text, in English: no space
    before : ; ! ? and English quotes."""
    text = _SPACE_PUNCT.sub(r"\1", text)
    text = text.replace("«", "\u201c").replace("»", "\u201d")
    return re.sub("[ \u00a0\u202f]+\u201d", "\u201d", re.sub("\u201c[ \u00a0\u202f]+", "\u201c", text))


def shared():
    """This module, under one name for every plugin."""
    mod = sys.modules.get(MODULE)
    if mod is None:
        spec = importlib.util.spec_from_file_location(MODULE, os.path.join(_HERE, "indx_i18n.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[MODULE] = mod
        spec.loader.exec_module(mod)
    return mod


def load(from_file):
    """The shared i18n module, for a plugin at from_file (its real path
    may be a symlink in klippy/plugins or klippy/extras)."""
    mod = sys.modules.get(MODULE)
    if mod is not None:
        return mod
    here = os.path.dirname(os.path.realpath(from_file))
    for cand in (os.path.join(here, "indx_i18n.py"), os.path.join(here, "..", "indx_i18n.py")):
        if os.path.isfile(cand):
            spec = importlib.util.spec_from_file_location(MODULE, cand)
            mod = importlib.util.module_from_spec(spec)
            sys.modules[MODULE] = mod
            spec.loader.exec_module(mod)
            return mod
    raise ImportError("indx_i18n.py not found next to %s" % from_file)
