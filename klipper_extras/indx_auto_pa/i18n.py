# INDX auto PA - T() for the messages of this package (see ../indx_i18n.py)
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
import importlib.util
import os
import sys


def _shared():
    mod = sys.modules.get("indx_auto_pa_i18n")
    if mod is None:
        path = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "indx_i18n.py")
        spec = importlib.util.spec_from_file_location("indx_auto_pa_i18n", path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["indx_auto_pa_i18n"] = mod
        spec.loader.exec_module(mod)
    return mod


I18N = _shared()
T = I18N.T
