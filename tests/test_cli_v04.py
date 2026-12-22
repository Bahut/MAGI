import contextlib
import http.server
import io
import json
import os
import pathlib
import tempfile
import threading
import unittest
from unittest import mock

from fakes import FakeClient

from magi import cli, instance
from magi.discussion import Discussion
from magi.gui.core import AppCore
from magi.gui.server import GuiServer, serve_in_thread
from magi.personas import load_personas
from magi.store import Store

PERSONAS = load_personas()


def args(*argv, parser=cli.build_parser):
    return parser().parse_args(list(argv))


class ConfigPrecedence(unittest.TestCase):
    def test_cli_beats_file_beats_defaults_for_both_entry_points(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = pathlib.Path(tmp) / "c.json"
            cfg.write_text(json.dumps({"model": "dari-berkas", "num_ctx": 3072, "num_predict": 128, "db": f"{tmp}/saved.db"}))
            for parser in (cli.build_parser, cli.build_gui_parser):
                eff, _, _, _ = cli.effective_config(args("--config", str(cfg), parser=parser))
                self.assertEqual((eff["model"], eff["num_ctx"], eff["num_predict"], eff["endpoint"]), ("dari-berkas", 3072, 128, "http://127.0.0.1:11434"))
                self.assertEqual(str(cli.resolve_db(args("--config", str(cfg), parser=parser), eff)), f"{tmp}/saved.db")
                a = args("--config", str(cfg), "--model", "cli", "--ctx", "4096", "--db", f"{tmp}/cli.db", parser=parser)
                eff, _, _, _ = cli.effective_config(a)
                self.assertEqual((eff["model"], eff["num_ctx"], eff["num_predict"]), ("cli", 4096, 128))  # yang tak diberikan tetap dari berkas
                self.assertEqual(str(cli.resolve_db(a, eff)), f"{tmp}/cli.db")

    def test_invalid_values_rejected_and_lan_endpoint_only_for_chat(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = ("--config", f"{tmp}/x.json")
            with self.assertRaises(Exception):
                cli.effective_config(args(*c, "--ctx", "100"))
            lan = args(*c, "--endpoint", "http://10.0.0.5:11434")
            with self.assertRaises(Exception):
                cli.effective_config(lan)  # GUI/berkas: hanya loopback
            self.assertEqual(cli.effective_config(lan, lan_endpoint_ok=True)[0]["endpoint"], "http://10.0.0.5:11434")  # chat: sadar dan sengaja

    def test_db_cannot_be_changed_from_web_page(self):
        core = AppCore(Store(":memory:"), PERSONAS, {"model": "m"}, client_factory=lambda e, t: FakeClient())
        core.update_settings({"num_predict": 100, "db": "/tmp/jahat.db"})
        self.assertNotIn("jahat", json.dumps(core.settings.get("db")))
        self.assertEqual(core.settings.get("db"), None)


class InstanceReuse(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"MAGI_STATE_DIR": f"{self.tmp.name}/state"})
        self.env.start()
        self.db = f"{self.tmp.name}/m.db"
        self.store = Store(self.db)
        self.core = AppCore(self.store, PERSONAS, {"model": "m"}, client_factory=lambda e, t: FakeClient(), db_path=self.db)
        self.srv = GuiServer("127.0.0.1", 0, self.core, token="TOKEN-REUSE-1")
        serve_in_thread(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.store.close()
        self.env.stop()
        self.tmp.cleanup()

    def test_verified_instance_is_found_and_url_has_token(self):
        instance.write(self.db, self.srv.port, "TOKEN-REUSE-1", "t")
        found = instance.find_running(self.db)
        self.assertEqual(found["pid"], os.getpid())
        self.assertEqual(found["url"], f"http://127.0.0.1:{self.srv.port}/?t=TOKEN-REUSE-1")
        self.assertEqual(oct(instance.record_path(self.db).stat().st_mode & 0o777), "0o600")

    def test_wrong_token_other_db_and_foreign_service_are_not_trusted(self):
        instance.write(self.db, self.srv.port, "TOKEN-SALAH", "t")
        self.assertIsNone(instance.find_running(self.db))  # token tidak cocok -> 403
        instance.write(self.db, self.srv.port, "TOKEN-REUSE-1", "t")
        other = f"{self.tmp.name}/lain.db"
        self.assertIsNone(instance.find_running(other))  # database lain: tidak ada catatan
        rec = json.loads(instance.record_path(self.db).read_text())
        rec["pid"] += 1  # catatan basi: pid tidak sama dengan yang diakui server
        instance.record_path(self.db).write_text(json.dumps(rec))
        self.assertIsNone(instance.find_running(self.db))

        class Foreign(http.server.BaseHTTPRequestHandler):  # program lain di port itu: menjawab apa saja
            def do_GET(self):
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"app":"lain"}')
            def log_message(self, *a): pass
        fs = http.server.HTTPServer(("127.0.0.1", 0), Foreign)
        threading.Thread(target=fs.serve_forever, daemon=True).start()
        try:
            instance.write(self.db, fs.server_address[1], "x", "t")
            self.assertIsNone(instance.find_running(self.db))
        finally:
            fs.shutdown(); fs.server_close()

    def test_missing_or_corrupt_record_means_not_running(self):
        self.assertIsNone(instance.find_running(self.db))
        p = instance.record_path(self.db)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{rusak")
        self.assertIsNone(instance.find_running(self.db))

    def test_second_gui_reuses_and_chat_refuses_while_gui_owns_db(self):
        instance.write(self.db, self.srv.port, "TOKEN-REUSE-1", "t")
        cfg = f"{self.tmp.name}/c.json"
        with mock.patch("magi.gui.server.GuiServer") as made, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["--no-browser", "--db", self.db, "--config", cfg]), 0)
        made.assert_not_called()  # tidak membuat server kedua
        self.assertIn("sudah berjalan", out.getvalue())
        self.assertIn("TOKEN-REUSE-1", out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["chat", "--db", self.db, "--config", cfg]), 1)
        self.assertIn("sedang memakai database ini", out.getvalue())
        instance.remove(self.db)
        self.assertFalse(instance.record_path(self.db).exists())


class Launcher(unittest.TestCase):
    def test_install_writes_exec_script_without_touching_path_and_never_clobbers_foreign_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path_before = os.environ["PATH"]
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cli.main(["install-launcher", "--dir", f"{tmp}/bin"]), 0)
            dest = pathlib.Path(tmp) / "bin" / "magi"
            text = dest.read_text()
            self.assertIn("-m magi", text)
            self.assertIn(cli.LAUNCHER_MARK, text)
            self.assertTrue(os.access(dest, os.X_OK))
            self.assertIn("belum ada di PATH", out.getvalue())
            self.assertEqual(os.environ["PATH"], path_before)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["install-launcher", "--dir", f"{tmp}/bin"]), 1)  # sudah ada: tidak ditimpa tanpa --force
                self.assertEqual(cli.main(["install-launcher", "--dir", f"{tmp}/bin", "--force"]), 0)
            foreign = pathlib.Path(tmp) / "bin2" / "magi"
            foreign.parent.mkdir()
            foreign.write_text("#!/bin/sh\necho milik-lain\n")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["install-launcher", "--dir", str(foreign.parent), "--force"]), 1)
            self.assertIn("milik-lain", foreign.read_text())


class TerminalMemory(unittest.TestCase):
    def make(self):
        store = Store(":memory:")
        d = Discussion(store, FakeClient(), PERSONAS, "m")
        term = cli.Term()
        app = cli.App(term, store, None, PERSONAS, [], d)
        return app, store

    def run_cmd(self, app, line):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            app.handle_command(line)
        return out.getvalue()

    def test_add_list_deactivate_activate_delete(self):
        app, store = self.make()
        self.assertIn("Belum ada ingatan", self.run_cmd(app, "/ingatan"))
        self.assertIn("disimpan", self.run_cmd(app, "/fakta semua Gajiku Rp3.000.000 per bulan"))
        self.assertIn("Lingkup sesi butuh sesi aktif", self.run_cmd(app, "/fakta sesi sesuatu"))
        self.assertIn("disimpan", self.run_cmd(app, "/catatan rei semua Aku condong ke A karena murah"))
        ms = {m.owner: m for m in store.list_memories()}
        self.assertEqual((ms["shared"].kind, ms["REI"].kind), ("fact", "note"))
        self.assertIn("bertentangan", self.run_cmd(app, "/fakta semua Gajiku Rp4.000.000 per bulan"))
        listing = self.run_cmd(app, "/ingatan")
        self.assertIn("Bersama", listing); self.assertIn("REI", listing)
        mid = ms["shared"].id
        self.assertIn("dinonaktifkan", self.run_cmd(app, f"/lupakan {mid}"))
        self.assertEqual(store.get_memory(mid).status, "superseded")
        self.assertIn("[NONAKTIF]", self.run_cmd(app, "/ingatan"))
        self.assertIn("diaktifkan", self.run_cmd(app, f"/aktifkan {mid}"))
        self.assertIn("dihapus", self.run_cmd(app, f"/hapus-ingatan {mid}"))
        self.assertIsNone(store.get_memory(mid))

    def test_invalid_commands_do_not_change_store(self):
        app, store = self.make()
        before = len(store.list_memories())
        for bad in ("/fakta dunia x", "/catatan KAISAR semua x", "/lupakan 999", "/lupakan abc", "/fakta semua   "):
            out = self.run_cmd(app, bad)
            self.assertTrue(out.strip(), bad)  # selalu ada penjelasan
        self.assertEqual(len(store.list_memories()), before)

    def test_history_shows_final_answer_and_cycle_runs_seven_calls(self):
        app, store = self.make()
        client = app.d.client
        with contextlib.redirect_stdout(io.StringIO()):
            app.send("Haruskah aku ambil tawaran ini?")
        self.assertEqual(len(client.calls), 7)
        out = self.run_cmd(app, "/history")
        self.assertIn("[JAWABAN MAGI]", out)
        self.assertIn("7 panggilan", cli.HELP)


if __name__ == "__main__":
    unittest.main()
