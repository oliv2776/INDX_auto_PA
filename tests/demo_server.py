"""Try the web interface without a printer, with Python alone.

The same stand-in for Moonraker as tests/mock_moonraker.py, served with the
standard library only: no pip install (aiohttp, numpy), so it runs behind
a firewall that blocks PyPI. Python 3.7 or later, on Linux, macOS or
Windows.

  python3 tests/demo_server.py            (Windows: py tests\\demo_server.py)
  then open http://localhost:7125/server/indx_auto_pa/web/

Everything in the page works on a fake printer: profiles, guided path,
brands (with Internet), Orca export and check, flow ratio test (the G-code
is written to the demo's G-code folder), chamber soak, FR/EN. The Results
tab starts with sample measurements. Starting a new simulated measurement
needs numpy; without it the page says so and the rest goes on.

Options: --port 7125, --config <folder> (default: a folder in the system's
temporary folder), --fresh (start again from the samples).
"""
import argparse
import asyncio
import base64
import email.parser
import email.policy
import hashlib
import json
import mimetypes
import os
import socket
import struct
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import mock_moonraker as mm  # noqa: E402

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class WsClient:
    """One websocket connection (RFC 6455, text frames), for Server: it
    calls `await client.send_str(text)` from its event loop."""

    def __init__(self, sock):
        self.sock = sock
        self.lock = threading.Lock()
        self.closed = False

    def _send(self, opcode, data):
        n = len(data)
        if n < 126:
            head = struct.pack("!BB", 0x80 | opcode, n)
        elif n < 65536:
            head = struct.pack("!BBH", 0x80 | opcode, 126, n)
        else:
            head = struct.pack("!BBQ", 0x80 | opcode, 127, n)
        with self.lock:
            self.sock.sendall(head + data)

    async def send_str(self, text):
        if self.closed:
            raise ConnectionError("closed")
        try:
            self._send(0x1, text.encode("utf-8"))
        except OSError:
            self.closed = True
            raise

    def _read(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("closed")
            buf += chunk
        return buf

    def messages(self):
        """The text messages received, until the browser closes."""
        parts = []
        while True:
            b1, b2 = self._read(2)
            fin, opcode = b1 & 0x80, b1 & 0x0F
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack("!H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack("!Q", self._read(8))[0]
            mask = self._read(4) if b2 & 0x80 else b"\0\0\0\0"
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(self._read(n)))
            if opcode == 0x8:                     # close
                try:
                    self._send(0x8, data[:2])
                except OSError:
                    pass
                return
            if opcode == 0x9:                     # ping
                self._send(0xA, data)
                continue
            if opcode in (0x0, 0x1):
                parts.append(data)
                if fin:
                    yield b"".join(parts).decode("utf-8")
                    parts = []


class Handler(BaseHTTPRequestHandler):
    server_version = "IndxAutoPaDemo/1"
    protocol_version = "HTTP/1.1"     # the websocket handshake asks for it
    srv = None            # mock_moonraker.Server
    loop = None           # its asyncio loop, in a thread

    def log_message(self, fmt, *args):   # quiet
        pass

    def _send_file(self, path, headers=None):
        if not os.path.isfile(path):
            return self.send_error(404)
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _inside(self, base, rel):
        p = os.path.realpath(os.path.join(base, rel))
        return p if p.startswith(os.path.realpath(base) + os.sep) or p == os.path.realpath(base) else None

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if path == "/websocket":
            return self._websocket()
        if path in ("/", "/server/indx_auto_pa/web"):
            self.send_response(302)
            self.send_header("Location", "/server/indx_auto_pa/web/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        for prefix, base, extra in (
                ("/server/indx_auto_pa/web/", os.path.join(mm.ROOT, "web"), None),
                ("/server/files/config/", self.srv.config_dir, None),
                ("/ofd/", os.path.join(mm.ROOT, "tests", "fixtures", "ofd"), {"Access-Control-Allow-Origin": "*"})):
            if path.startswith(prefix):
                rel = path[len(prefix):] or ("index.html" if prefix.endswith("/web/") else "")
                p = self._inside(base, rel)
                return self._send_file(p, extra) if p else self.send_error(404)
        self.send_error(404)

    def do_POST(self):
        if urlsplit(self.path).path != "/server/files/upload":
            return self.send_error(404)
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n)
        msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
            b"Content-Type: " + self.headers.get("Content-Type", "").encode() + b"\r\n\r\n" + body)
        fields, upload = {}, None
        for part in msg.iter_parts():
            name = part.get_param("name", header="content-disposition")
            if part.get_filename():
                upload = (os.path.basename(part.get_filename()), part.get_payload(decode=True) or b"")
            else:
                fields[name] = (part.get_payload(decode=True) or b"").decode("utf-8")
        if fields.get("root") != "config" or not upload:
            return self.send_error(400)
        d = self._inside(self.srv.config_dir, fields.get("path", ""))
        if not d:
            return self.send_error(400)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, upload[0]), "wb") as f:
            f.write(upload[1])
        out = json.dumps({"result": {"item": {"path": upload[0], "root": "config"},
                                     "action": "create_file"}}).encode()
        self.send_response(201)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def _websocket(self):
        key = self.headers.get("Sec-WebSocket-Key")
        if not key or "websocket" not in (self.headers.get("Upgrade") or "").lower():
            return self.send_error(400)
        accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
        self.send_response(101, "Switching Protocols")
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.wfile.flush()
        self.close_connection = True
        client = WsClient(self.connection)
        self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.loop.call_soon_threadsafe(self.srv.clients.add, client)
        try:
            for text in client.messages():
                asyncio.run_coroutine_threadsafe(self.srv.rpc(client, json.loads(text)), self.loop)
        except (ConnectionError, OSError, ValueError):
            pass
        finally:
            client.closed = True
            self.loop.call_soon_threadsafe(self.srv.clients.discard, client)


def main():
    ap = argparse.ArgumentParser(description="INDX auto PA: the web page on a fake printer, Python alone")
    ap.add_argument("--port", type=int, default=7125)
    ap.add_argument("--config", default=os.path.join(tempfile.gettempdir(), "indx_auto_pa_demo"))
    ap.add_argument("--fresh", action="store_true", help="start again from the samples")
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser")
    a = ap.parse_args()
    if a.fresh:
        for d in (a.config, mm.gcodes_dir(a.config)):
            if os.path.isdir(d):
                mm.shutil.rmtree(d)
    first = not os.path.isdir(os.path.join(a.config, "indx_auto_pa"))
    os.makedirs(a.config, exist_ok=True)
    g = mm.gcodes_dir(a.config)
    os.makedirs(g, exist_ok=True)
    for src, dst in (("orca_abs_voron.gcode", "link_bottom2_ABS.gcode"),
                     ("orca_sunlu_pla.gcode", "benchy_SUNLU_PLA.gcode")):
        if not os.path.exists(os.path.join(g, dst)):
            mm.shutil.copy(os.path.join(mm.ROOT, "tests", "fixtures", src), os.path.join(g, dst))
    if first:
        mm.seed_from_fixtures(a.config)
    srv = mm.Server(a.config)
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    asyncio.run_coroutine_threadsafe(srv.status_loop(), loop)
    Handler.srv, Handler.loop = srv, loop
    httpd = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    httpd.daemon_threads = True
    url = "http://localhost:%d/server/indx_auto_pa/web/" % a.port
    print("INDX auto PA, demo on a fake printer: %s" % url)
    print("  data: %s (and %s)" % (a.config, g))
    if not mm.has_numpy():
        print("  numpy missing: new simulated measurements are off; the rest works")
    print("  Ctrl+C to stop", flush=True)
    if not a.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
