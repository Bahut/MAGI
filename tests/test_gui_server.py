import http.client
import json
import re
import threading
import time
import unittest
from pathlib import Path

from fakes import GatedClient

from magi.gui.core import AppCore
from magi.gui.server import COOKIE, GuiServer, serve_in_thread
from magi.personas import load_personas
from magi.store import Store

STATIC = Path(__file__).resolve().parents[1] / "src" / "magi" / "gui" / "static"


class Env:
    def __init__(self, client=None):
        self.client = client or GatedClient()
        self.store = Store(":memory:")
        self.core = AppCore(self.store, load_personas(), {"model": "model-uji"}, client_factory=lambda e, t: self.client)
        self.srv = GuiServer("127.0.0.1", 0, self.core, token="TOKEN-UJI-123")
        self.thread = serve_in_thread(self.srv)
        self.port = self.srv.port

    def req(self, method, path, body=None, cookie=True, host=None, headers=None, raw=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": host or f"127.0.0.1:{self.port}"}
        if cookie:
            h["Cookie"] = f"{COOKIE}=TOKEN-UJI-123"
        if method == "POST":
            h.setdefault("X-Magi-Request", "1")
            h["Content-Type"] = "application/json"
        h.update(headers or {})
        data = raw if raw is not None else (json.dumps(body) if body is not None else None)
        c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        for k, v in h.items():
            if v is not None:
                c.putheader(k, v)
        if data is not None:
            c.putheader("Content-Length", str(len(data.encode() if isinstance(data, str) else data)))
        c.endheaders(data.encode() if isinstance(data, str) else data)
        r = c.getresponse()
        b = r.read()
        c.close()
        return r.status, dict(r.getheaders()), b

    def js(self, *a, **k):
        st, h, b = self.req(*a, **k)
        return st, (json.loads(b) if b and "json" in h.get("Content-Type", "") else b)

    def close(self):
        self.core.cancel()
        self.client.gate.set()
        self.srv.shutdown()
        self.srv.server_close()


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.e = Env()

    def tearDown(self):
        self.e.close()

    def test_binds_loopback_only(self):
        self.assertEqual(self.e.srv.server_address[0], "127.0.0.1")
        for bad in ("0.0.0.0", "192.168.1.5", "example.com", ""):
            with self.assertRaises(ValueError):
                GuiServer(bad, 0, self.e.core)

    def test_no_cookie_denied_everywhere(self):
        for path in ("/", "/app.js", "/api/state", "/api/models", "/api/events?run=1"):
            st, _, _ = self.e.req("GET", path, cookie=False)
            self.assertEqual(st, 403, path)
        st, _, _ = self.e.req("POST", "/api/send", {"text": "x"}, cookie=False)
        self.assertEqual(st, 403)

    def test_token_exchange_sets_httponly_samesite_cookie_and_redirects_clean(self):
        st, h, _ = self.e.req("GET", "/?t=TOKEN-UJI-123", cookie=False)
        self.assertEqual(st, 302)
        self.assertEqual(h["Location"], "/")
        sc = h["Set-Cookie"]
        self.assertIn("HttpOnly", sc)
        self.assertIn("SameSite=Strict", sc)
        self.assertIn("TOKEN-UJI-123", sc)
        st, _, _ = self.e.req("GET", "/?t=salah", cookie=False)
        self.assertEqual(st, 403)
        st, _, _ = self.e.req("GET", "/api/state", headers={"Cookie": f"{COOKIE}=salah"}, cookie=False)
        self.assertEqual(st, 403)

    def test_host_header_must_be_loopback_with_this_port(self):
        for host in ("evil.example.com", f"evil.example.com:{self.e.port}", "127.0.0.1:1", f"127.0.0.1.evil.com:{self.e.port}"):
            st, _, _ = self.e.req("GET", "/api/state", host=host)
            self.assertEqual(st, 403, host)
        self.assertEqual(self.e.req("GET", "/api/state", headers={"Host": ""})[0], 403)  # Host kosong
        for host in (f"localhost:{self.e.port}", f"127.0.0.1:{self.e.port}"):
            self.assertEqual(self.e.req("GET", "/api/state", host=host)[0], 200)

    def test_post_requires_custom_header_same_origin_json_and_size_limit(self):
        self.assertEqual(self.e.req("POST", "/api/session/new", {}, headers={"X-Magi-Request": None})[0], 403)
        self.assertEqual(self.e.req("POST", "/api/session/new", {}, headers={"Origin": "http://evil.example.com"})[0], 403)
        self.assertEqual(self.e.req("POST", "/api/session/new", {}, headers={"Origin": f"http://127.0.0.1:{self.e.port}"})[0], 200)
        self.assertEqual(self.e.req("POST", "/api/session/new", {}, headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.e.req("POST", "/api/session/new", raw="{rusak")[0], 400)
        self.assertEqual(self.e.req("POST", "/api/session/new", raw="[1,2]")[0], 400)
        st, _ = self.e.js("POST", "/api/send", raw=json.dumps({"text": "a" * 200_000}))
        self.assertEqual(st, 413)
        self.assertEqual(self.e.client.calls, [])

    def test_static_allowlist_and_path_traversal(self):
        for path in ("/../../etc/passwd", "/%2e%2e/%2e%2e/etc/passwd", "/static/../index.html", "/app.py", "/index.html", "/personas.toml",
                     "/..%2fpyproject.toml", "//etc/passwd", "/api/../../x"):
            self.assertEqual(self.e.req("GET", path)[0], 404, path)
        for path in ("/", "/app.css", "/app.js", "/reducer.js"):
            self.assertEqual(self.e.req("GET", path)[0], 200, path)

    def test_security_headers(self):
        _, h, body = self.e.req("GET", "/")
        csp = h["Content-Security-Policy"]
        self.assertIn("script-src 'self'", csp)
        self.assertNotIn("unsafe-inline", csp)
        self.assertNotIn("unsafe-eval", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertEqual(h["Referrer-Policy"], "no-referrer")
        self.assertEqual(h["Cache-Control"], "no-store")
        self.assertNotIn(b"<script>", body.replace(b'<script src=', b""))  # tanpa skrip inline

    def test_unsupported_methods(self):
        self.assertEqual(self.e.req("PUT", "/api/state", {})[0], 405)
        self.assertEqual(self.e.req("DELETE", "/api/state")[0], 405)

    def test_api_error_codes(self):
        self.assertEqual(self.e.js("GET", "/api/history?session=999")[0], 404)
        self.assertEqual(self.e.js("GET", "/api/history?session=abc")[0], 400)
        self.assertEqual(self.e.js("GET", "/api/events?run=x")[0], 400)
        self.assertEqual(self.e.js("POST", "/api/send", {"text": ""})[0], 400)
        self.assertEqual(self.e.js("POST", "/api/session/load", {"id": 999})[0], 404)
        self.assertEqual(self.e.js("POST", "/api/tidak-ada", {})[0], 404)
        st, j = self.e.js("POST", "/api/settings", {"endpoint": "http://example.com"})
        self.assertEqual((st, j["code"]), (400, "invalid"))


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.e = Env()

    def tearDown(self):
        self.e.close()

    def follow(self, run, timeout=15):
        evs, after, t0 = [], 0, time.time()
        while time.time() - t0 < timeout:
            st, j = self.e.js("GET", f"/api/events?run={run}&after={after}&wait=2")
            self.assertEqual(st, 200)
            evs += j["events"]
            after = j["next"]
            if j["done"]:
                return evs
        self.fail("timeout")

    def test_state_has_no_fake_metrics(self):
        st, j = self.e.js("GET", "/api/state")
        self.assertEqual(st, 200)
        blob = json.dumps(j).lower()
        for word in ("confidence", "keyakinan", "konsensus", "consensus", "approved", "telemetry", "score"):
            self.assertNotIn(word, blob)
        self.assertTrue(j["experimental"])
        self.assertEqual([p["name"] for p in j["personas"]], ["SHINJI", "ASUKA", "REI"])

    def test_full_cycle_over_http_streaming_and_persistence(self):
        st, j = self.e.js("POST", "/api/send", {"text": "halo dunia"})
        self.assertEqual(st, 200)
        evs = self.follow(j["run_id"])
        self.assertEqual(evs[-1]["status"], "completed")
        self.assertEqual(sum(e["t"] == "token" for e in evs) > 6, True)  # bertahap, bukan satu blok
        st, state = self.e.js("GET", "/api/state")
        self.assertEqual(state["session_id"], j["session_id"])
        self.assertEqual(len(state["cycles"][0]["responses"]), 6)
        self.assertEqual(state["cycles"][0]["status"], "completed")
        self.assertIsNone(state["active"])
        self.assertEqual(state["sessions"][0]["cycles"], 1)

    def test_second_send_conflict_cancel_and_resume_over_http(self):
        self.e.client.hold = True
        st, j = self.e.js("POST", "/api/send", {"text": "satu"})
        self.assertEqual(st, 200)
        self.assertTrue(self.e.client.first_token.wait(5))
        st, err = self.e.js("POST", "/api/send", {"text": "dua"})
        self.assertEqual((st, err["code"]), (409, "busy"))
        st, state = self.e.js("GET", "/api/state")  # "reload": state menyebut siklus aktif
        self.assertEqual(state["active"]["run_id"], j["run_id"])
        st, ev = self.e.js("GET", f"/api/events?run={j['run_id']}&after=0&wait=0")  # replay dari awal
        self.assertEqual(ev["events"][0]["t"], "run_start")
        self.assertEqual(self.e.js("POST", "/api/cancel", {})[1], {"cancelled": True})
        evs = self.follow(j["run_id"])
        self.assertEqual(evs[-1]["status"], "stopped")
        self.assertEqual(self.e.js("GET", "/api/state")[1]["cycles"][0]["responses"], [])

    def test_session_endpoints(self):
        j1 = self.e.js("POST", "/api/send", {"text": "a"})[1]
        self.follow(j1["run_id"])
        self.assertEqual(self.e.js("POST", "/api/session/new", {})[0], 200)
        self.assertIsNone(self.e.js("GET", "/api/state")[1]["session_id"])
        j2 = self.e.js("POST", "/api/send", {"text": "b"})[1]
        self.follow(j2["run_id"])
        st, h = self.e.js("GET", f"/api/history?session={j1['session_id']}")
        self.assertEqual([c["user"] for c in h["cycles"]], ["a"])
        st, l = self.e.js("POST", "/api/session/load", {"id": j1["session_id"]})
        self.assertEqual((st, [c["user"] for c in l["cycles"]]), (200, ["a"]))
        self.assertEqual(self.e.js("GET", "/api/state")[1]["session_id"], j1["session_id"])

    def test_model_and_settings_endpoints(self):
        self.assertTrue(self.e.js("GET", "/api/models")[1]["ok"])
        self.assertEqual(self.e.js("POST", "/api/model", {"model": "model-uji"})[0], 200)
        self.assertEqual(self.e.js("POST", "/api/model", {"model": "x"})[0], 400)
        st, j = self.e.js("POST", "/api/settings", {"num_ctx": 3072, "num_predict": 200})
        self.assertEqual((st, j["settings"]["num_ctx"]), (200, 3072))


class StaticSafetyTests(unittest.TestCase):
    def test_no_dangerous_dom_sinks(self):
        for f in ("app.js", "reducer.js", "index.html"):
            text = (STATIC / f).read_text(encoding="utf-8")
            for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "setTimeout(\"", "javascript:"):
                self.assertNotIn(sink, text, f"{f}: {sink}")

    def test_no_inline_scripts_styles_or_handlers_and_no_external_resources(self):
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        self.assertFalse(re.search(r"<script(?![^>]*\ssrc=)", html))
        self.assertNotRegex(html, r"\sstyle=")
        self.assertNotRegex(html, r"\son\w+=")
        self.assertNotRegex(html, r'(src|href)="https?://')
        css = (STATIC / "app.css").read_text(encoding="utf-8")
        self.assertNotRegex(css, r"url\(\s*['\"]?https?://")
        self.assertNotIn("@import", css)

    def test_required_labels_and_no_fake_telemetry(self):
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        for needle in ("Eksperimental", "Agen dapat salah mengatribusikan pendapat, mengarang fakta, atau keliru menghitung.",
                       "TERMINAL DOGMA", "CENTRAL DOGMA", "+ Sesi baru", "Jawaban MAGI", "Lihat diskusi", "Salin jawaban", "+ Tambah ingatan", "tujuh panggilan", "Pengaturan", "Bantuan", "Berhenti",
                       "Enter kirim", "Database sesi"):
            self.assertIn(needle, html)
        self.assertNotIn("SQLite", html)  # penjelasan teknis tidak di area utama/sidebar
        sidebar = html[html.index('<aside id="terminalDogma"'):html.index("</aside>")]
        for gone in ("SQLite", "v0.4", "Database", "/tmp"):
            self.assertNotIn(gone, sidebar)
        js = (STATIC / "app.js").read_text(encoding="utf-8")
        for word in ("confidence", "keyakinan", "konsensus", "APPROVED", "DENIED", "Math.random"):
            self.assertNotIn(word, html + js)
        self.assertEqual(html.count("Agen dapat salah mengatribusikan"), 1)  # tidak diulang di tempat lain
        self.assertNotIn("known issues", js.lower())  # detail masalah hanya di Bantuan, bukan tiap respons

    def test_memory_help_states_real_behavior_and_no_stale_claims(self):
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("belum tersedia", html)  # klaim lama (v0.3) sudah tidak benar
        self.assertNotIn("target v0.4", html)
        for needle in ("hanya bila kamu memintanya", "tidak pernah catatan agen lain", "bukan ringkasan AI",
                       "respons parsial tidak dicatat", "Menghapus atau menonaktifkan ingatan tidak mengubah percakapan lama"):
            self.assertIn(needle, html)


if __name__ == "__main__":
    unittest.main()
