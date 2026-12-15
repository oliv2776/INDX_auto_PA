"""tests/demo_server.py: the web page on a fake printer with Python alone,
numpy and aiohttp blocked as on a machine behind a firewall."""
import base64
import json
import os
import socket
import struct
import subprocess
import sys
import time
import urllib.request

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCKED = ("import sys, runpy; sys.modules['numpy'] = None; sys.modules['aiohttp'] = None; "
           "sys.argv = ['demo_server.py'] + sys.argv[1:]; "
           "runpy.run_path(%r, run_name='__main__')" % os.path.join(HERE, "demo_server.py"))


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    port = _free_port()
    cfg = str(tmp_path_factory.mktemp("demo") / "config")
    proc = subprocess.Popen([sys.executable, "-c", BLOCKED, "--port", str(port), "--config", cfg,
                             "--no-browser"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            cwd=str(tmp_path_factory.mktemp("cwd")))
    base = "http://127.0.0.1:%d" % port
    for _ in range(100):
        try:
            urllib.request.urlopen(base + "/server/indx_auto_pa/web/", timeout=1)
            break
        except OSError:
            time.sleep(0.1)
    else:
        proc.kill()
        pytest.fail(proc.stdout.read().decode())
    yield base, port, cfg
    proc.kill()
    out = proc.stdout.read().decode()
    assert "numpy missing" in out and "Traceback" not in out, out


class Ws:
    """A tiny websocket client (masked text frames), standard library."""

    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=10)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(("GET /websocket HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\n"
                        "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
                        "Sec-WebSocket-Version: 13\r\n\r\n" % key).encode())
        head = b""
        while b"\r\n\r\n" not in head:
            head += self.s.recv(1)
        assert head.startswith(b"HTTP/1.1 101")
        self.n = 0

    def _recv(self, n):
        buf = b""
        while len(buf) < n:
            buf += self.s.recv(n - len(buf))
        return buf

    def call(self, method, params=None, timeout=20):
        self.n += 1
        data = json.dumps({"jsonrpc": "2.0", "method": method, "params": params or {}, "id": self.n}).encode()
        mask = os.urandom(4)
        n = len(data)
        head = struct.pack("!BB", 0x81, 0x80 | n) if n < 126 else struct.pack("!BBH", 0x81, 0x80 | 126, n)
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))
        t0 = time.time()
        while time.time() - t0 < timeout:
            b1, b2 = self._recv(2)
            ln = b2 & 0x7F
            if ln == 126:
                ln = struct.unpack("!H", self._recv(2))[0]
            elif ln == 127:
                ln = struct.unpack("!Q", self._recv(8))[0]
            msg = json.loads(self._recv(ln).decode())
            if msg.get("id") == self.n:
                return msg
        raise TimeoutError(method)


def test_page_files_and_samples(demo):
    base, port, cfg = demo
    html = urllib.request.urlopen(base + "/server/indx_auto_pa/web/").read().decode()
    assert "app.js" in html and "i18n_en.js" in html
    js = urllib.request.urlopen(base + "/server/indx_auto_pa/web/i18n_en.js")
    assert "javascript" in js.headers["Content-Type"]
    ws = Ws(port)
    listing = ws.call("server.files.get_directory", {"path": "config/indx_auto_pa"})["result"]
    names = [f["filename"] for f in listing["files"]]
    assert sum(n.endswith(".json") and n != "profiles.json" for n in names) == 3
    st = ws.call("printer.objects.subscribe", {"objects": {"indx_auto_pa": None}})["result"]["status"]
    assert set(st["indx_auto_pa"]["profiles"]) >= {"PLA", "PETG"}


def test_commands_upload_and_numpy_message(demo):
    base, port, cfg = demo
    ws = Ws(port)
    assert ws.call("printer.gcode.script", {"script": "INDX_AUTO_PA_PROFILE NAME=DEMO MATERIAL=PLA TEMP=210"})["result"] == "ok"
    # the page's upload (multipart), parsed without cgi
    boundary = "----iap"
    body = ("--%s\r\nContent-Disposition: form-data; name=\"root\"\r\n\r\nconfig\r\n"
            "--%s\r\nContent-Disposition: form-data; name=\"path\"\r\n\r\nindx_auto_pa\r\n"
            "--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"orca_start.gcode\"\r\n"
            "Content-Type: application/octet-stream\r\n\r\nPRINT_START EXTRUDER={nozzle_temperature[0]} "
            "BED=[bed_temperature_initial_layer_single]\r\n--%s--\r\n" % ((boundary,) * 4)).encode()
    req = urllib.request.Request(base + "/server/files/upload", data=body, method="POST",
                                 headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    assert urllib.request.urlopen(req).status == 201
    assert ws.call("printer.gcode.script", {"script": "INDX_FLOW_RATIO_TEST FILAMENT=DEMO"})["result"] == "ok"
    text = open(cfg + "_gcodes/indx_flow_ratio_DEMO.gcode").read()
    assert "PRINT_START EXTRUDER=210 BED=60" in text
    # a simulated measurement needs numpy: a clear error, no hang
    err = ws.call("printer.gcode.script", {"script": "INDX_AUTO_PA FILAMENT=DEMO"})["error"]["message"]
    assert "numpy" in err
    got = urllib.request.urlopen(base + "/server/files/config/indx_auto_pa/orca_start.gcode").read().decode()
    assert got.startswith("PRINT_START")
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(base + "/server/files/config/../../etc/passwd")
