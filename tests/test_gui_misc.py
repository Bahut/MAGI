import shutil
import subprocess
import pathlib
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from magi import cli
from magi.store import Store

ROOT = Path(__file__).resolve().parents[1]


class CliRoutingTests(unittest.TestCase):
    def test_default_and_gui_open_gui_chat_opens_terminal(self):
        with mock.patch.object(cli, "gui_main", return_value=11) as g, mock.patch.object(cli, "chat_main", return_value=22) as c:
            self.assertEqual(cli.main([]), 11)
            self.assertEqual(cli.main(["--port", "9000"]), 11)
            self.assertEqual(cli.main(["gui", "--no-browser"]), 11)
            self.assertEqual(g.call_args_list[-1].args[0], ["--no-browser"])
            self.assertEqual(cli.main(["chat"]), 22)
            self.assertEqual(cli.main(["chat", "--model", "x", "--ctx", "3072"]), 22)
            self.assertEqual(c.call_args_list[-1].args[0], ["--model", "x", "--ctx", "3072"])

    def test_terminal_parser_defaults_none_and_effective_config_gives_original_defaults(self):
        a = cli.build_parser().parse_args([])
        self.assertEqual((a.ctx, a.num_predict, a.read_timeout, a.endpoint), (None, None, None, None))
        with tempfile.TemporaryDirectory() as tmp:
            a.config = pathlib.Path(tmp) / "tidak-ada.json"
            eff = cli.effective_config(a)[0]
        self.assertEqual((eff["num_ctx"], eff["num_predict"], eff["read_timeout"], eff["endpoint"]), (4096, 220, 180.0, "http://127.0.0.1:11434"))
        for opt in ("--model", "--endpoint", "--ctx", "--num-predict", "--no-think", "--db", "--personas", "--info", "--debug-payload"):
            self.assertIn(opt, cli.build_parser().format_help())

    def test_gui_parser_defaults_none_so_config_is_not_shadowed(self):
        a = cli.build_gui_parser().parse_args([])
        self.assertEqual((a.ctx, a.num_predict, a.endpoint, a.port, a.model), (None, None, None, None, None))
        self.assertFalse(a.no_browser)

    def test_gui_rejects_non_loopback_endpoint_from_cli(self):
        self.assertEqual(cli.main(["--endpoint", "http://10.0.0.5:11434", "--no-browser"]), 2)
        self.assertEqual(cli.main(["--ctx", "100", "--no-browser"]), 2)

    def test_gui_main_serves_localhost_and_stops(self):
        import json
        import os
        import tempfile
        import time
        import urllib.request
        from magi.gui import server as srv

        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"MAGI_STATE_DIR": tempfile.mkdtemp(dir=tmp)}):
            out, url_holder = [], {}
            real = srv.GuiServer

            class Spy(real):
                def __init__(self, *a, **k):
                    super().__init__(*a, **k)
                    url_holder["srv"] = self

            argv = ["--no-browser", "--port", "0", "--db", f"{tmp}/m.db", "--config", f"{tmp}/c.json"]
            with mock.patch("magi.gui.server.GuiServer", Spy):
                t = threading.Thread(target=lambda: out.append(cli.main(argv)), daemon=True)
                t.start()
                for _ in range(100):
                    if "srv" in url_holder:
                        break
                    time.sleep(0.05)
                s = url_holder["srv"]
                self.assertTrue(s.url().startswith("http://127.0.0.1:"))
                time.sleep(0.2)
                s.shutdown()  # menghentikan serve_forever -> gui_main membersihkan dan kembali
                t.join(10)
            self.assertEqual(out, [0])
            self.assertFalse(t.is_alive())


class StoreThreadSafetyTests(unittest.TestCase):
    def test_concurrent_writers_and_readers(self):
        s = Store(":memory:")
        sid = s.create_session()
        errs = []

        def writer(k):
            try:
                for i in range(30):
                    cid, _ = s.start_cycle(sid, f"m{k}-{i}", "m")
                    s.add_response(cid, "REI", "A", 0, "t")
                    s.finish_cycle(cid, "completed")
            except Exception as e:  # noqa: BLE001
                errs.append(e)

        def reader():
            try:
                for _ in range(60):
                    s.get_cycles(sid)
                    s.list_sessions()
            except Exception as e:  # noqa: BLE001
                errs.append(e)

        ts = [threading.Thread(target=writer, args=(k,)) for k in range(4)] + [threading.Thread(target=reader) for _ in range(3)]
        [t.start() for t in ts]
        [t.join(20) for t in ts]
        self.assertEqual(errs, [])
        self.assertEqual(len(s.get_cycles(sid)), 120)
        self.assertEqual(sorted(c.seq for c in s.get_cycles(sid)), list(range(1, 121)))  # seq unik berurutan


@unittest.skipUnless(shutil.which("node"), "node tidak tersedia")
class ReducerJsTests(unittest.TestCase):
    def test_node_reducer_suite(self):
        r = subprocess.run(["node", "--test", str(ROOT / "tests" / "gui_reducer.test.js")], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-1000:])


class LauncherTests(unittest.TestCase):
    def test_launchers_exist_and_do_not_need_activation(self):
        sh = (ROOT / "bin" / "magi").read_text()
        self.assertIn(".venv/bin/python", sh)
        self.assertNotIn("activate", sh)
        self.assertTrue((ROOT / "bin" / "magi").stat().st_mode & 0o111)
        self.assertIn("Scripts\\python.exe", (ROOT / "bin" / "magi.cmd").read_text())
        self.assertIn("Scripts\\python.exe", (ROOT / "bin" / "magi.ps1").read_text())


class OllamaAbortTests(unittest.TestCase):
    def test_abort_active_unblocks_a_waiting_read_and_discussion_reports_stopped(self):
        import json
        import time
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        from magi.discussion import Discussion
        from magi.ollama import OllamaClient
        from magi.personas import load_personas

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.end_headers()
                try:
                    time.sleep(5)  # tidak mengirim token sama sekali
                except Exception:
                    pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            client = OllamaClient(f"http://127.0.0.1:{srv.server_port}", read_timeout=30)
            cancel = threading.Event()
            store = Store(":memory:")
            d = Discussion(store, client, load_personas(), "m", cancel=cancel, synthesis=False)
            sid = store.create_session()
            res = []
            t = threading.Thread(target=lambda: res.append(d.run_cycle(sid, "halo")))
            t.start()
            time.sleep(0.5)
            t0 = time.time()
            cancel.set()
            self.assertGreaterEqual(client.abort_active(), 1)
            t.join(5)
            self.assertFalse(t.is_alive())
            self.assertLess(time.time() - t0, 3)  # tidak menunggu read_timeout 30 dtk
            self.assertEqual(res[0].status, "stopped")
            self.assertEqual(store.get_cycles(sid)[0].responses, [])
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()


class VersionConsistency(unittest.TestCase):
    def test_package_cli_gui_and_metadata_agree(self):
        import contextlib
        import io
        import re
        import tomllib

        import magi

        meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        self.assertEqual(meta, magi.__version__)
        with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit):
            cli.main(["chat", "--version"])
        self.assertIn(f"magi {meta}", out.getvalue())
        html = (ROOT / "src" / "magi" / "gui" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn(f"v{meta}", html)
        self.assertRegex(meta, r"^\d+\.\d+\.\d+(a|b|rc)?\d*$")
