# INDX auto PA - Moonraker component: serves the web interface
#
# Copyright (C) 2026 INDX_auto_PA contributors
#
# Serves web/ of this checkout at /server/indx_auto_pa/web/. Stock Mainsail
# and Fluidd nginx setups already pass /server/ to Moonraker, so no nginx
# change is needed. Moonraker's register_static_file_handler would mark the
# files as downloads; its AuthorizedFileHandler serves them as pages and
# keeps Moonraker's authorization (trusted clients, API keys). Same approach
# as the INDX Suite interface (moonraker_extras/indx.py of BondtechAB/INDX).
#
# The page itself only uses Moonraker's standard API: the websocket
# (printer.gcode.script, printer.objects.subscribe, notify_gcode_response)
# and the file manager (config/indx_auto_pa/*.json).
#
# moonraker.conf:
#   [indx_auto_pa]
#
# This file may be distributed under the terms of the GNU AGPLv3 (or later).
from __future__ import annotations

import logging
import os
import pathlib

WEB_HREF = "/server/indx_auto_pa/web/"


class IndxAutoPaWeb:
    def __init__(self, config):
        self.server = config.get_server()
        here = pathlib.Path(os.path.realpath(__file__)).parent
        self.web = pathlib.Path(os.path.expanduser(
            config.get("web_path", str(here.parent / "web"))))
        self._register_web()

    def _register_web(self):
        if not self.web.is_dir():
            logging.warning("indx_auto_pa: no web folder at %s", self.web)
            return
        try:
            from .application import AuthorizedFileHandler

            class PageHandler(AuthorizedFileHandler):
                def set_extra_headers(self, path):
                    self.set_header("Cache-Control", "no-store, no-cache, must-revalidate")

            app = self.server.lookup_component("application")
            prefix = getattr(app, "_route_prefix", "")
            app.mutable_router.add_handler(
                "%s%s(.*)" % (prefix, WEB_HREF), PageHandler,
                {"path": str(self.web), "default_filename": "index.html"})
            logging.info("indx_auto_pa: interface at %s", WEB_HREF)
        except Exception:
            logging.exception("indx_auto_pa: could not serve the interface at %s", WEB_HREF)


def load_component(config):
    return IndxAutoPaWeb(config)
