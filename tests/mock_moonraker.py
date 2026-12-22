"""A stand-in for Moonraker, to try the web interface without a printer.

Serves web/ at /server/indx_auto_pa/web/, the config files at
/server/files/config/, and the websocket JSON-RPC the page uses. G-code
commands run the real indx_auto_pa module on the fake Klippy of the tests
(simulated nozzle and load cell), so a measurement started from the page
writes real result files.

  pip install aiohttp numpy
  python3 tests/mock_moonraker.py [--port 7125] [--config /tmp/iap_config] [--seed]
  then open http://localhost:7125/server/indx_auto_pa/web/

--seed runs one PA and one max flow measurement first, so the Results tab
has something to show.
"""
import argparse
import asyncio
import json
import os
import shlex
import shutil
import sys
import threading
import time

try:
    from aiohttp import web, WSMsgType
except ImportError:          # tests/demo_server.py serves the same Server without it
    web = WSMsgType = None

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "klipper_extras"))

from fake_klippy import CmdError, FakeConfig, FakeGcmd, FakePrinter, FakeStatusObj  # noqa: E402

# what the fake INDX Suite reports: ABS loaded in T0, and its presets
LOADED = {"active_tool": 0, "t0_material": "ABS", "t0_temp": 245, "t0_nozzle": 0.4,
          "t0_name": "Noir", "t0_fil_density": 1.04, "t0_fil_hc": 1.4}
PRESETS = {"PLA": {"temp": 210, "density": 1.24, "hc": 2.4}, "PETG": {"temp": 240, "density": 1.27, "hc": 1.3},
           "ABS": {"temp": 245, "density": 1.04, "hc": 1.4}, "ASA": {"temp": 250, "density": 1.07, "hc": 1.4},
           "TPU": {"temp": 230, "density": 1.21, "hc": 1.8}}
import indx_auto_pa  # noqa: E402


# what the Calibrations tab reads, as a printer half way through its calibrations
CALIB = {
    "configfile": {
        "settings": {
            "probe_eddy_current scanner": {"reg_drive_current": 14, "calibrate": "\n" + ",".join(
                "%.6f:%.3f" % (0.3 + i * 0.04, 3485412.0 - i * 900.0) for i in range(101))},
            "axis_twist_compensation": {"reference_probe": "load_cell_probe"},
            "input_shaper": {"shaper_type_x": "mzv", "shaper_freq_x": 54.2,
                             "shaper_type_y": "ei", "shaper_freq_y": 41.8},
            "resonance_tester": {"probe_points": "175, 175, 20"},
            "skew_correction": {},
            "fan": {"pin": "PF5", "min_power": 0.2, "max_power": 1.0},
        },
        "save_config_pending": True,
        "save_config_pending_items": {"probe_eddy_current scanner": {"calibrate": "..."}},
    },
    "axis_twist_compensation scanner": {"probe": "scanner", "reference_probe": "load_cell_probe",
                                        "calibrating": False, "mesh_matrix": [], "mesh_params": {}},
    "gcode_macro _INDX_STATE": {
        "groups": [["answer", "ok", "Watch the latch and answer"],
                   ["slide_ref", "ok", "Put T0 on the head by hand"],
                   ["plan", "ok", "Choose the plan for the rest"],
                   ["calibrate", "ok", "INDX calibrates and cleans the tip by itself"],
                   ["filament", "ok", "Push the filament into the tool"],
                   ["soak", "todo", "Bed soak time and part fan tuning (optional)"]],
        "done": 5, "total": 6, "next_group": "soak", "next_cmd": "INDX_CAL_SOAK",
        "next_group_text": "Runs by itself from a cold bed", "unsaved": ""},
    "bed_mesh": {"profile_name": "scanner_110", "profiles": {"scanner_110": {}, "default": {}}},
    "toolhead": {"max_velocity": 500.0, "max_accel": 12000.0, "minimum_cruise_ratio": 0.5,
                 "square_corner_velocity": 5.0},
    "tmc2240 stepper_x": {"run_current": 1.4, "hold_current": 1.4, "temperature": 47.5},
    "tmc2240 stepper_y": {"run_current": 1.4, "hold_current": 1.4, "temperature": 49.0},
    "tmc2240 extruder": {"run_current": 0.65, "hold_current": 0.65, "temperature": 56.0},
    "phase_correction": {"enabled": False, "active": {"stepper_x": False, "stepper_y": False},
                         "saved": 1797100000.0, "profile_ok": True, "profile_problems": {},
                         "profile_error": None, "broken": None, "calibrating": None,
                         "progress": None},
}
CALIB_OBJECTS = ["indx_eddy_check", "phase_correction", "gcode_macro INDX_STATUS",
                 "gcode_macro INDX_CAL_SCANNER_TWIST", "gcode_macro INDX_PRINT_SETUP",
                 "gcode_macro _INDX_STATE", "bed_mesh", "save_variables",
                 "axis_twist_compensation scanner", "configfile", "indx_auto_pa", "extruder",
                 "toolhead", "tmc2240 stepper_x", "tmc2240 stepper_y", "tmc2240 extruder"]


def gcodes_dir(config_dir):
    return config_dir.rstrip("/") + "_gcodes"


class FakeVsd:
    def __init__(self, folder):
        self.sdcard_dirname = folder

    def get_status(self, eventtime):
        return {"file_path": None}


class Sim:
    """The fake printer, rebuilt for each command with the right simulator."""

    def __init__(self, config_dir):
        self.config_dir = config_dir
        self.lock = threading.Lock()
        self.mod = None
        self.printer = None
        self.temp = 25.0
        self.target = 0.0
        self.last = {}
        self.last_flow = {}
        self.loaded = dict(LOADED)
        self._build(dict(k_true=0.042, seed=3))

    def _build(self, sim_kw):
        self.printer = FakePrinter(self.config_dir, sim_kw, 0)
        self.printer.objects["virtual_sdcard"] = FakeVsd(gcodes_dir(self.config_dir))
        self.printer.toolhead.extruder.temp = self.temp
        self.printer.toolhead.extruder.target = self.target
        self.printer.objects["save_variables"] = FakeStatusObj({"variables": self.loaded})
        self.printer.objects["gcode_macro LOAD_FILAMENT"] = FakeStatusObj({"filament_presets": PRESETS})
        self.mod = indx_auto_pa.load_config(FakeConfig(self.printer))
        self.printer.handlers["klippy:ready"]()
        self.mod._last, self.mod._last_flow = self.last, self.last_flow

    def status(self):
        ex = self.printer.toolhead.extruder
        return {
            "indx_auto_pa": self.mod.get_status(time.monotonic()),
            "extruder": {"temperature": ex.temp, "target": ex.target},
            "print_stats": {"state": "standby"},
            "webhooks": {"state": "ready", "state_message": "Printer is ready"},
        }

    def run(self, script):
        words = shlex.split(script)
        cmd = words[0].upper()
        params = dict(w.split("=", 1) for w in words[1:] if "=" in w)
        if cmd == "INDX_MAX_FLOW":
            self._build(dict(flow=True, q_melt=21.0, q_skip=28.0, seed=int(time.time()) % 50))
        elif cmd in ("INDX_AUTO_PA", "INDX_PA_MODEL"):
            self._build(dict(k_true=0.035 + (int(time.time()) % 5) * 0.004, seed=int(time.time()) % 50))
        elif cmd == "INDX_RETRACT_TEST":
            self._build(dict(retract=True, tau=0.15 + (int(time.time()) % 4) * 0.03, seed=int(time.time()) % 50))
        elif cmd == "INDX_FLOW_TEMPS":
            # the simulator's melting limit does not depend on the temperature
            self._build(dict(flow=True, q_melt=21.0, q_skip=28.0, seed=int(time.time()) % 50))
        gcmd = FakeGcmd(self.printer, params)
        fn = {"INDX_AUTO_PA": self.mod.cmd_INDX_AUTO_PA, "INDX_MAX_FLOW": self.mod.cmd_INDX_MAX_FLOW,
              "INDX_AUTO_PA_APPLY": self.mod.cmd_INDX_AUTO_PA_APPLY,
              "INDX_AUTO_PA_PROFILE": self.mod.cmd_INDX_AUTO_PA_PROFILE,
              "INDX_AUTO_PA_USE": self.mod.cmd_INDX_AUTO_PA_USE,
              "INDX_AUTO_PA_CHECK": self.mod.cmd_INDX_AUTO_PA_CHECK,
              "INDX_AUTO_PA_LANGUAGE": self.mod.cmd_INDX_AUTO_PA_LANGUAGE,
              "INDX_FLOW_RATIO_TEST": self.mod.cmd_INDX_FLOW_RATIO_TEST,
              "INDX_RETRACT_TEST": self.mod.cmd_INDX_RETRACT_TEST,
              "INDX_FLOW_TEMPS": self.mod.cmd_INDX_FLOW_TEMPS,
              "INDX_FLOW_TEMPS_USE": self.mod.cmd_INDX_FLOW_TEMPS_USE,
              "INDX_FILAMENT_HEAT": self.mod.cmd_INDX_FILAMENT_HEAT,
              "INDX_PA_MODEL": self.mod.cmd_INDX_PA_MODEL,
              "INDX_AUTO_PA_CALIBRATE": self.mod.cmd_INDX_AUTO_PA_CALIBRATE,
              "INDX_AUTO_PA_REANALYSE": self.mod.cmd_INDX_AUTO_PA_REANALYSE}.get(cmd)
        if fn is None:
            self.printer.gcode.responses.append("// mock: %s ignored" % script)
            return
        fn(gcmd)
        ex = self.printer.toolhead.extruder
        self.temp, self.target = ex.temp, ex.target
        self.last, self.last_flow = self.mod._last, self.mod._last_flow


class Server:
    def __init__(self, config_dir):
        self.config_dir = config_dir
        self.sim = Sim(config_dir)
        self.clients = set()
        self.busy = None   # fake activity while a command runs
        self.printed = []  # files started with printer.print.start
        self.db = {}       # Moonraker database: (namespace, key) -> value
        self.print_state = {"state": "standby", "filename": ""}
        self.chamber = {"active": False, "sensor": "temperature_sensor chamber",
                        "temperature_now": 31.0, "targets": {"ABS": 45.0}, "last": None}

    async def broadcast(self, method, params):
        msg = json.dumps({"jsonrpc": "2.0", "method": method, "params": params})
        for ws in list(self.clients):
            try:
                await ws.send_str(msg)
            except Exception:
                self.clients.discard(ws)

    def status(self):
        s = self.sim.status()
        s["indx_chamber_soak"] = dict(self.chamber)
        s["print_stats"] = dict(self.print_state)
        if self.busy is not None:
            s["indx_auto_pa"]["activity"] = dict(self.busy, elapsed_s=round(time.monotonic() - self.busy["t0"], 1))
        return s

    async def status_loop(self):
        last = None
        while True:
            await asyncio.sleep(0.25)
            s = self.status()
            if s != last:
                await self.broadcast("notify_status_update", [s, time.monotonic()])
                last = s

    async def gcode(self, script):
        kind = script.split()[0].upper()
        if kind == "INDX_CHAMBER_SOAK":
            # a short fake wait, ended by the skip file like the real one
            skip = os.path.join(self.config_dir, "indx_auto_pa", "chamber_skip")
            temp, end = 31.0, "timeout"
            for i in range(120):
                if os.path.exists(skip):
                    os.remove(skip)
                    end = "skipped"
                    break
                temp += 0.1
                self.chamber.update(active=True, material="ABS", target=45.0, temperature=round(temp, 1),
                                    rate=0.8, eta_min=round((45.0 - temp) / 0.8, 1),
                                    elapsed_min=round(i * 0.25 / 60, 1), timeout_min=30)
                await asyncio.sleep(0.25)
            self.chamber = {"active": False, "sensor": "temperature_sensor chamber",
                            "temperature_now": round(temp, 1), "targets": {"ABS": 45.0},
                            "last": {"result": end}}
            return
        sim = self.sim
        before = len(sim.printer.gcode.responses)
        if kind in ("INDX_AUTO_PA", "INDX_MAX_FLOW", "INDX_FLOW_TEMPS", "INDX_RETRACT_TEST") and not has_numpy():
            raise ImportError("numpy")
        if kind in ("INDX_AUTO_PA", "INDX_MAX_FLOW", "INDX_RETRACT_TEST"):
            # show the page a few seconds of the real states first
            for state, dur in (("homing", 1.0), ("heating", 1.0)):
                self.busy = {"state": state, "eta_s": 0.0, "t0": time.monotonic()}
                await asyncio.sleep(dur)
            self.busy = {"state": "sweep" if kind == "INDX_AUTO_PA" else "flow",
                         "eta_s": 6.0, "t0": time.monotonic()}
            await asyncio.sleep(3.0)
            self.busy = {"state": "analysis", "eta_s": 0.0, "t0": time.monotonic()}
        try:
            await asyncio.get_running_loop().run_in_executor(None, sim.run, script)
        finally:
            self.busy = None
        for line in sim.printer.gcode.responses[before:]:
            for ln in line.splitlines():
                await self.broadcast("notify_gcode_response", ["// " + ln])
        await self.broadcast("notify_filelist_changed", [{"action": "create_file", "item": {
            "root": "config", "path": "indx_auto_pa/x.json"}}])

    def list_dir(self, path):
        assert path.startswith("config/")
        d = os.path.join(self.config_dir, path[len("config/"):])
        if not os.path.isdir(d):
            raise FileNotFoundError("Directory does not exist (%s)" % path)
        files = []
        for n in sorted(os.listdir(d)):
            p = os.path.join(d, n)
            if os.path.isfile(p):
                st = os.stat(p)
                files.append({"filename": n, "modified": st.st_mtime, "size": st.st_size})
        return {"dirs": [], "files": files, "disk_usage": {}, "root_info": {"name": "config"}}

    async def rpc(self, ws, msg):
        method, params, mid = msg.get("method"), msg.get("params") or {}, msg.get("id")
        try:
            if method == "server.connection.identify":
                result = {"connection_id": id(ws)}
            elif method == "printer.objects.subscribe":
                result = {"eventtime": time.monotonic(), "status": self.status()}
            elif method == "printer.objects.list":
                result = {"objects": CALIB_OBJECTS}
            elif method == "printer.objects.query":
                allst = dict(CALIB)
                allst["save_variables"] = {"variables": dict(LOADED, indx_print={"mesh": "adaptive"})}
                allst.update(self.status())
                result = {"eventtime": time.monotonic(),
                          "status": {k: allst[k] for k in params.get("objects", {}) if k in allst}}
            elif method == "server.files.list" and params.get("root") == "gcodes":
                d = gcodes_dir(self.config_dir)
                result = [{"path": n, "modified": os.path.getmtime(os.path.join(d, n)),
                           "size": os.path.getsize(os.path.join(d, n)), "permissions": "rw"}
                          for n in sorted(os.listdir(d)) if os.path.isfile(os.path.join(d, n))]
            elif method == "server.files.get_directory":
                result = self.list_dir(params["path"])
            elif method == "server.files.delete_file":
                p = os.path.join(self.config_dir, params["path"][len("config/"):])
                os.remove(p)
                result = {"item": {"path": params["path"], "root": "config"}, "action": "delete_file"}
            elif method == "printer.gcode.script":
                await self.gcode(params["script"])
                result = "ok"
            elif method == "printer.emergency_stop":
                result = "ok"
            elif method == "printer.print.start":
                # a short fake print of the file
                fn = params["filename"]
                if not os.path.isfile(os.path.join(gcodes_dir(self.config_dir), fn)):
                    raise FileNotFoundError(fn)
                self.printed.append(fn)
                self.print_state = {"state": "printing", "filename": fn}

                async def finish():
                    await asyncio.sleep(3)
                    self.print_state = {"state": "complete", "filename": fn}
                asyncio.ensure_future(finish())
                result = "ok"
            elif method == "server.mock.printed":
                result = list(self.printed)
            elif method == "server.database.get_item":
                key = (params.get("namespace"), params.get("key"))
                if key not in self.db:
                    raise KeyError("Key '%s' in namespace '%s' not found" % (key[1], key[0]))
                result = {"namespace": key[0], "key": key[1], "value": self.db[key]}
            elif method == "server.database.post_item":
                self.db[(params.get("namespace"), params.get("key"))] = params.get("value")
                result = {"namespace": params.get("namespace"), "key": params.get("key"), "value": params.get("value")}
            else:
                raise ValueError("Method not found: %s" % method)
            await ws.send_str(json.dumps({"jsonrpc": "2.0", "result": result, "id": mid}))
        except (CmdError, FileNotFoundError, ValueError, KeyError, OSError) as e:
            await ws.send_str(json.dumps({"jsonrpc": "2.0", "id": mid,
                                          "error": {"code": 400, "message": str(e)}}))
        except ImportError as e:
            # numpy missing: the simulated measurements cannot run
            await ws.send_str(json.dumps({"jsonrpc": "2.0", "id": mid, "error": {"code": 400, "message":
                "%s : sans numpy, les mesures simulées ne marchent pas (le reste de la page, si)" % e}}))

    async def ws_handler(self, request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        self.clients.add(ws)
        try:
            async for m in ws:
                if m.type == WSMsgType.TEXT:
                    asyncio.ensure_future(self.rpc(ws, json.loads(m.data)))
        finally:
            self.clients.discard(ws)
        return ws

    async def upload(self, request):
        form = await request.post()
        assert form.get("root") == "config"
        f = form["file"]
        d = os.path.join(self.config_dir, form.get("path", ""))
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, os.path.basename(f.filename)), "wb") as out:
            out.write(f.file.read())
        return web.json_response({"result": {"item": {"path": f.filename, "root": "config"},
                                             "action": "create_file"}})

    async def config_file(self, request):
        rel = request.match_info["path"]
        p = os.path.realpath(os.path.join(self.config_dir, rel))
        if not p.startswith(os.path.realpath(self.config_dir)) or not os.path.isfile(p):
            raise web.HTTPNotFound()
        return web.FileResponse(p)

    async def ofd_file(self, request):
        # a few filaments of the Open Filament Database (tests/fixtures/ofd),
        # served like its static API, with its CORS header
        rel = request.match_info["path"]
        base = os.path.join(ROOT, "tests", "fixtures", "ofd")
        p = os.path.realpath(os.path.join(base, rel))
        if not p.startswith(os.path.realpath(base)) or not os.path.isfile(p):
            raise web.HTTPNotFound()
        return web.FileResponse(p, headers={"Access-Control-Allow-Origin": "*"})

    async def web_file(self, request):
        rel = request.match_info["path"] or "index.html"
        base = os.path.join(ROOT, "web")
        p = os.path.realpath(os.path.join(base, rel))
        if not p.startswith(os.path.realpath(base)) or not os.path.isfile(p):
            raise web.HTTPNotFound()
        return web.FileResponse(p, headers={"Cache-Control": "no-store"})


def seed_from_fixtures(config_dir):
    """Results and profiles saved from a seed run (tests/fixtures/demo), for
    a machine without numpy."""
    src = os.path.join(ROOT, "tests", "fixtures", "demo")
    dst = os.path.join(config_dir, "indx_auto_pa")
    os.makedirs(dst, exist_ok=True)
    for n in os.listdir(src):
        shutil.copy(os.path.join(src, n), os.path.join(dst, n))


def has_numpy():
    try:
        import numpy  # noqa: F401
        return True
    except ImportError:
        return False


def seed(sim):
    sim.run("INDX_AUTO_PA TEMP=215 FILAMENT=PLA APPLY=0 MODE=GRID")
    time.sleep(1.1)
    sim.run("INDX_AUTO_PA TEMP=240 FILAMENT=PETG APPLY=0")
    time.sleep(1.1)
    sim.run("INDX_RETRACT_TEST TEMP=240 FILAMENT=PETG FLOW=10")
    time.sleep(1.1)
    sim.run("INDX_MAX_FLOW TEMP=230 FILAMENT=PETG")
    # the fake reactor never fires the heater timer: give the newest max flow
    # result made-up heater curves, so the interface shows its heater charts
    d = os.path.join(sim.config_dir, "indx_auto_pa")
    newest = sorted(f for f in os.listdir(d) if f.startswith("flow_") and f.endswith(".json"))[-1]
    p = os.path.join(d, newest)
    data = json.load(open(p))
    c = data["curves"]
    c["temp_mean"] = [round(230.0 - max(0.0, q - 24.0) * 0.9, 2) for q in c["flow"]]
    c["temp_min"] = [round(t - 0.4, 2) for t in c["temp_mean"]]
    c["power_mean"] = [round(min(1.0, 0.3 + 0.024 * q), 3) for q in c["flow"]]
    data["notes"].append("mock : courbes de chauffe inventées pour l'interface")
    json.dump(data, open(p, "w"), indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=7125)
    ap.add_argument("--config", default="/tmp/iap_config")
    ap.add_argument("--seed", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="empty the config folder first")
    a = ap.parse_args()
    if a.fresh and os.path.isdir(a.config):
        shutil.rmtree(a.config)
    os.makedirs(a.config, exist_ok=True)
    g = gcodes_dir(a.config)
    if a.fresh and os.path.isdir(g):
        shutil.rmtree(g)
    os.makedirs(g, exist_ok=True)
    shutil.copy(os.path.join(ROOT, "tests", "fixtures", "orca_abs_voron.gcode"),
                os.path.join(g, "link_bottom2_ABS.gcode"))
    shutil.copy(os.path.join(ROOT, "tests", "fixtures", "orca_sunlu_pla.gcode"),
                os.path.join(g, "benchy_SUNLU_PLA.gcode"))
    srv = Server(a.config)
    if a.seed:
        seed(srv.sim)
    app = web.Application()
    app.router.add_get("/websocket", srv.ws_handler)
    app.router.add_get("/server/files/config/{path:.*}", srv.config_file)
    app.router.add_post("/server/files/upload", srv.upload)
    app.router.add_get("/ofd/{path:.*}", srv.ofd_file)
    app.router.add_get("/server/indx_auto_pa/web/{path:.*}", srv.web_file)

    async def start_bg(app_):
        app_["status"] = asyncio.ensure_future(srv.status_loop())

    app.on_startup.append(start_bg)
    print("http://localhost:%d/server/indx_auto_pa/web/" % a.port, flush=True)
    web.run_app(app, port=a.port, print=None)


if __name__ == "__main__":
    main()
