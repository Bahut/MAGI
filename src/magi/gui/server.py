"""Server HTTP lokal untuk GUI MAGI (stdlib saja).

Keamanan:
- hanya mengikat loopback (127.0.0.1 / ::1); alamat lain ditolak saat dibuat;
- token acak per proses; masuk lewat /?t=TOKEN lalu dipindah ke cookie HttpOnly SameSite=Strict;
- header Host harus alamat loopback dengan port ini (melawan DNS rebinding);
- POST wajib header X-Magi-Request, Origin (jika ada) harus asal yang sama, JSON, ukuran dibatasi;
- berkas statis hanya dari daftar putih; CSP ketat; tanpa log isi percakapan.
"""

from __future__ import annotations

import hmac
import json
import secrets
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import parse_qs, urlparse

from .core import AppCore, Busy, Invalid, NotFound

COOKIE = "magi_access"
MAX_BODY = 100_000
STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/app.css": ("app.css", "text/css; charset=utf-8"),
          "/app.js": ("app.js", "application/javascript; charset=utf-8"), "/reducer.js": ("reducer.js", "application/javascript; charset=utf-8")}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
DENIED_PAGE = ("<!doctype html><meta charset=utf-8><title>MAGI</title><body style=\"font:16px system-ui;padding:2em\">"
               "<h1>Akses ditolak</h1><p>Buka MAGI lewat alamat lengkap yang dicetak di terminal "
               "saat menjalankan <code>magi</code> (memuat <code>?t=...</code>).</p></body>")


class GuiServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"  # di Windows SO_REUSEADDR mengizinkan pembajakan port

    def __init__(self, host: str, port: int, core: AppCore, token: str | None = None):
        if host not in LOOPBACK_HOSTS:
            raise ValueError("GUI hanya boleh mengikat alamat loopback (127.0.0.1, ::1, localhost).")
        self.address_family = socket.AF_INET6 if host == "::1" else socket.AF_INET
        super().__init__(("127.0.0.1" if host == "localhost" else host, port), _Handler)
        self.core, self.token = core, token or secrets.token_urlsafe(24)
        self.host = host
        self.port = self.server_address[1]

    def allowed_hosts(self) -> set[str]:
        p = self.port
        return {f"127.0.0.1:{p}", f"localhost:{p}", f"[::1]:{p}"}

    def handle_error(self, request, client_address) -> None:  # klien menutup koneksi di tengah respons: wajar, jangan cetak
        import sys as _s

        if isinstance(_s.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)

    def url(self) -> str:
        h = "[::1]" if self.host == "::1" else self.host
        return f"http://{h}:{self.port}/?t={self.token}"


class _Handler(BaseHTTPRequestHandler):
    server_version = "MAGI"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    server: GuiServer

    def log_message(self, *a):  # tidak mencetak apa pun (jangan membocorkan isi percakapan/token ke log)
        pass

    # ----- util
    def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, obj) -> None:
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _err(self, status: int, code: str, msg: str) -> None:
        if status >= 400:
            self.close_connection = True  # body permintaan mungkin belum dibaca; jangan pakai ulang koneksi
        self._json(status, {"error": msg, "code": code})

    def _cookie_ok(self) -> bool:
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE and hmac.compare_digest(v.encode(), self.server.token.encode()):
                return True
        return False

    def _host_ok(self) -> bool:
        return (self.headers.get("Host") or "") in self.server.allowed_hosts()

    def _origin_ok(self) -> bool:
        o = self.headers.get("Origin")
        if o is None:
            return True
        return o in {f"http://{h}" for h in self.server.allowed_hosts()}

    def _guard(self, post: bool) -> bool:
        if not self._host_ok():
            self._err(403, "forbidden", "Host tidak diizinkan.")
            return False
        if not self._cookie_ok():
            self._err(403, "forbidden", "Akses ditolak.")
            return False
        if post:
            if self.headers.get("X-Magi-Request") != "1" or not self._origin_ok():
                self._err(403, "forbidden", "Permintaan lintas-asal ditolak.")
                return False
        return True

    def _body(self) -> dict | None:
        try:
            n = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            self._err(400, "invalid", "Content-Length tidak valid.")
            return None
        if n > MAX_BODY:
            self._err(413, "too_large", "Permintaan terlalu besar.")
            return None
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            self._err(415, "invalid", "Harus application/json.")
            return None
        try:
            data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            self._err(400, "invalid", "JSON tidak valid.")
            return None
        if not isinstance(data, dict):
            self._err(400, "invalid", "Badan harus objek JSON.")
            return None
        return data

    # ----- GET
    def do_GET(self) -> None:
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if not self._host_ok():
            return self._err(403, "forbidden", "Host tidak diizinkan.")
        if u.path == "/" and "t" in q:  # pintu masuk: tukar token dengan cookie lalu bersihkan URL
            if hmac.compare_digest(q["t"][0].encode(), self.server.token.encode()):
                return self._send(302, b"", "text/plain", {"Location": "/", "Set-Cookie": f"{COOKIE}={self.server.token}; HttpOnly; SameSite=Strict; Path=/"})
            return self._send(403, DENIED_PAGE.encode(), "text/html; charset=utf-8")
        if not self._cookie_ok():
            if u.path == "/":
                return self._send(403, DENIED_PAGE.encode(), "text/html; charset=utf-8")
            return self._err(403, "forbidden", "Akses ditolak.")
        if u.path in STATIC:
            name, ctype = STATIC[u.path]
            try:
                data = resources.files("magi.gui").joinpath("static", name).read_bytes()
            except OSError:
                return self._err(404, "not_found", "Tidak ditemukan.")
            return self._send(200, data, ctype)
        core = self.server.core
        try:
            if u.path == "/api/state":
                return self._json(200, core.state())
            if u.path == "/api/models":
                return self._json(200, core.ollama_status())
            if u.path == "/api/identity":
                return self._json(200, core.identity())
            if u.path == "/api/memory":
                return self._json(200, {"memories": core.memories(q.get("owner", [None])[0], q.get("status", [None])[0])})
            if u.path == "/api/history":
                return self._json(200, {"cycles": core.history(int(q.get("session", ["x"])[0]))})
            if u.path == "/api/events":
                run = int(q.get("run", ["0"])[0]); after = max(0, int(q.get("after", ["0"])[0])); wait = float(q.get("wait", ["0"])[0])
                return self._json(200, core.events(run, after, wait))
        except NotFound as e:
            return self._err(404, "not_found", str(e))
        except Invalid as e:
            return self._err(400, "invalid", str(e))
        except (ValueError, TypeError):
            return self._err(400, "invalid", "Parameter tidak valid.")
        return self._err(404, "not_found", "Tidak ditemukan.")

    # ----- POST
    def do_POST(self) -> None:
        if not self._guard(post=True):
            return
        data = self._body()
        if data is None:
            return
        core, path = self.server.core, urlparse(self.path).path
        try:
            if path == "/api/send":
                return self._json(200, core.send(data.get("text")))
            if path == "/api/cancel":
                return self._json(200, {"cancelled": core.cancel()})
            if path == "/api/session/new":
                core.new_session()
                return self._json(200, {"ok": True})
            if path == "/api/session/load":
                return self._json(200, {"cycles": core.load_session(data.get("id"))})
            if path == "/api/model":
                return self._json(200, core.set_model(data.get("model")))
            if path == "/api/settings":
                return self._json(200, {"settings": core.update_settings(data)})
            if path == "/api/memory/add":
                return self._json(200, core.memory_add(data))
            if path == "/api/memory/update":
                return self._json(200, core.memory_update(data.get("id"), data))
            if path == "/api/memory/delete":
                return self._json(200, core.memory_delete(data.get("id")))
        except Busy as e:
            return self._err(409, "busy", str(e))
        except Invalid as e:
            return self._err(400, "invalid", str(e))
        except NotFound as e:
            return self._err(404, "not_found", str(e))
        return self._err(404, "not_found", "Tidak ditemukan.")

    def do_PUT(self) -> None:
        self._err(405, "method", "Metode tidak didukung.")

    do_DELETE = do_PATCH = do_PUT


def serve_in_thread(server: GuiServer) -> threading.Thread:
    t = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    t.start()
    return t
