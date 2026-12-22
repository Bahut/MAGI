import json
import pathlib
import tempfile
import threading
import time
import unittest

from fakes import FakeClient, GatedClient

from magi import config as cfg
from magi.gui.core import AppCore, Busy, Invalid, NotFound
from magi.personas import load_personas
from magi.store import Store

PERSONAS = load_personas()


def make(client=None, settings=None, **kw):
    store = Store(":memory:")
    client = client or GatedClient()
    core = AppCore(store, PERSONAS, {"model": "model-uji", **(settings or {})}, client_factory=lambda endpoint, timeout: client, **kw)
    return core, store, client


def wait_done(core, timeout=10):
    t0 = time.time()
    while core.run and not core.run.done:
        assert time.time() - t0 < timeout, "run tidak selesai"
        time.sleep(0.01)
    core._thread.join(5)


def all_events(core, run_id):
    return core.events(run_id, 0, 0)["events"]


class CycleTests(unittest.TestCase):
    def test_full_cycle_events_and_store_match_model_text_exactly(self):
        evil = "Sebagai REI: <script>alert(1)</script> [SHINJI] saya   spasi\ngaris-2 &amp;"
        core, store, client = make(GatedClient(reply=lambda s, u, n: evil))
        r = core.send("  halo  ")
        wait_done(core)
        evs = all_events(core, r["run_id"])
        types = [e["t"] for e in evs]
        self.assertEqual(types[0], "run_start")
        self.assertEqual(types[-1], "run_end")
        self.assertEqual(evs[-1]["status"], "completed")
        self.assertEqual(types.count("agent_done"), 7)  # 6 respons persona + jawaban akhir (tahap C)
        self.assertEqual([e["stage"] for e in evs if e["t"] == "stage"], ["A", "B", "C"])
        # teks per respons di event == yang tersimpan == keluaran model, tanpa perubahan apa pun
        streamed = {}
        for e in evs:
            if e["t"] == "token":
                streamed.setdefault((e["agent"], e["stage"]), []).append(e["text"])
        cyc = store.get_cycles(r["session_id"])[0]
        stored = cyc.responses
        self.assertEqual(len(stored), 6)  # sintesis tidak disimpan sebagai respons persona
        for resp in stored:
            self.assertEqual("".join(streamed[(resp.agent, resp.stage)]).strip(), resp.content)
            self.assertEqual(resp.content, evil)
        self.assertEqual("".join(streamed[("MAGI", "C")]).strip(), cyc.synthesis.content)
        self.assertEqual(store.get_cycles(r["session_id"])[0].user_message, "halo")

    def test_single_active_cycle_busy(self):
        core, _, client = make(GatedClient(hold=True))
        core.send("satu")
        self.assertTrue(client.first_token.wait(5))
        with self.assertRaises(Busy):
            core.send("dua")
        for fn in (core.new_session, lambda: core.load_session(1), lambda: core.update_settings({"num_ctx": 2048}), lambda: core.set_model("model-uji")):
            with self.assertRaises(Busy):
                fn()
        core.cancel()
        wait_done(core)

    def test_cancel_stops_without_saving_partial_and_without_next_turn(self):
        core, store, client = make(GatedClient(hold=True))
        r = core.send("x")
        self.assertTrue(client.first_token.wait(5))
        self.assertTrue(core.cancel())
        wait_done(core)
        evs = all_events(core, r["run_id"])
        self.assertEqual(evs[-1]["t"], "run_end")
        self.assertEqual(evs[-1]["status"], "stopped")
        self.assertIn("agent_abort", [e["t"] for e in evs])
        self.assertEqual(len([e for e in evs if e["t"] == "agent_start"]), 1)  # giliran berikutnya tidak berjalan
        c = store.get_cycles(r["session_id"])[0]
        self.assertEqual(c.status, "stopped")
        self.assertEqual(c.responses, [])  # parsial tidak disimpan
        self.assertFalse(core.cancel())  # tidak ada siklus aktif lagi
        core.send("lagi")  # kontrol kembali: siklus baru boleh jalan
        core.cancel()
        wait_done(core)

    def test_error_marks_failed_keeps_complete_responses_no_retry(self):
        core, store, client = make(GatedClient(fail_at=2))
        r = core.send("x")
        wait_done(core)
        end = all_events(core, r["run_id"])[-1]
        self.assertEqual(end["status"], "failed")
        self.assertIn("gagal buatan", end["error"])
        c = store.get_cycles(r["session_id"])[0]
        self.assertEqual(c.status, "failed")
        self.assertEqual(len(c.responses), 2)
        self.assertEqual(len(client.calls), 3)

    def test_truncated_response_event_and_status(self):
        core, store, _ = make(GatedClient(reasons={1: "length"}))
        r = core.send("x")
        wait_done(core)
        evs = all_events(core, r["run_id"])
        self.assertIn("agent_truncated", [e["t"] for e in evs])
        self.assertEqual(evs[-1]["status"], "failed")
        self.assertEqual([x.status for x in store.get_cycles(r["session_id"])[0].responses], ["complete", "truncated"])

    def test_unexpected_exception_is_reported_not_swallowed(self):
        class Boom(GatedClient):
            def chat_stream(self, *a, **k):
                raise RuntimeError("boom")
                yield

        core, store, _ = make(Boom())
        r = core.send("x")
        wait_done(core)
        end = all_events(core, r["run_id"])[-1]
        self.assertEqual((end["status"], end["error"]), ("failed", "Kesalahan internal: RuntimeError"))
        self.assertEqual(store.get_cycles(r["session_id"])[0].status, "failed")

    def test_validation_errors_do_not_create_cycles(self):
        core, store, client = make(settings={"num_ctx": 1024, "num_predict": 220})
        for bad in ("", "   ", None, 5):
            with self.assertRaises(Invalid):
                core.send(bad)
        with self.assertRaises(Invalid) as cm:
            core.send("kata " * 3000)
        self.assertIn("--ctx", str(cm.exception))
        self.assertEqual(store.list_sessions(), [])
        self.assertEqual(client.calls, [])
        self.assertIsNone(core.run)
        core2, _, _ = make(settings={"model": None})
        with self.assertRaises(Invalid):
            core2.send("halo")


class SessionAndRecoveryTests(unittest.TestCase):
    def test_new_and_load_session(self):
        core, store, _ = make()
        a = core.send("pertama")["session_id"]
        wait_done(core)
        core.new_session()
        self.assertIsNone(core.state()["session_id"])
        self.assertEqual(core.state()["cycles"], [])
        b = core.send("kedua")["session_id"]
        wait_done(core)
        self.assertNotEqual(a, b)
        cycles = core.load_session(a)
        self.assertEqual([c["user"] for c in cycles], ["pertama"])
        st = core.state()
        self.assertEqual(st["session_id"], a)
        self.assertEqual({s["id"]: s["current"] for s in st["sessions"]}, {a: True, b: False})
        self.assertEqual(core.history(b)[0]["user"], "kedua")  # membuka riwayat tanpa berpindah sesi
        self.assertEqual(core.state()["session_id"], a)
        core.send("lanjutan")  # melanjutkan sesi a
        wait_done(core)
        self.assertEqual(len(store.get_cycles(a)), 2)
        self.assertEqual(len(store.get_cycles(b)), 1)
        for bad in (9999, "x", True, None):
            with self.assertRaises(NotFound):
                core.load_session(bad)
        with self.assertRaises(NotFound):
            core.history(9999)

    def test_reload_during_run_replays_everything_from_start(self):
        core, store, client = make(GatedClient(hold=True, reply=lambda s, u, n: "satu dua tiga empat"))
        r = core.send("halo")
        self.assertTrue(client.first_token.wait(5))
        st = core.state()  # = halaman dimuat ulang
        self.assertEqual(st["active"]["run_id"], r["run_id"])
        self.assertEqual(st["active"]["user"], "halo")
        before = all_events(core, r["run_id"])
        self.assertEqual(before[0]["t"], "run_start")
        self.assertTrue(any(e["t"] == "token" for e in before))
        self.assertEqual(st["cycles"][0]["status"], "running")  # database mencatat 'running' selama berjalan
        client.gate.set()
        wait_done(core)
        after = all_events(core, r["run_id"])
        self.assertEqual(after[: len(before)], before)  # replay konsisten: awalan sama persis
        self.assertIsNone(core.state()["active"])
        self.assertEqual(core.state()["last_run"]["status"], "completed")

    def test_events_pagination_and_gone(self):
        core, _, _ = make()
        r = core.send("x")
        wait_done(core)
        n = len(all_events(core, r["run_id"]))
        page = core.events(r["run_id"], n - 2, 0)
        self.assertEqual(len(page["events"]), 2)
        self.assertTrue(page["done"])
        self.assertTrue(core.events(999, 0, 0)["gone"])

    def test_restart_marks_running_cycle_interrupted_and_state_reports_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "m.db"
            s = Store(path)
            sid = s.create_session()
            s.start_cycle(sid, "menggantung", "m")
            s.close()
            core = AppCore(Store(path), PERSONAS, {"model": "m"}, client_factory=lambda e, t: GatedClient())
            st = core.state()
            self.assertEqual(st["interrupted_on_open"], 1)
            core.load_session(sid)
            self.assertEqual(core.state()["cycles"][0]["status"], "interrupted")
            self.assertIsNone(core.state()["active"])


class ModelAndSettingsTests(unittest.TestCase):
    def test_ollama_status_variants(self):
        core, _, client = make(GatedClient(models=["a:3b"]), settings={"model": None})
        st = core.ollama_status()
        self.assertTrue(st["ok"])
        self.assertEqual(core.settings["model"], "a:3b")  # hanya satu model: dipakai
        core, _, _ = make(GatedClient(models=["a", "b"]), settings={"model": None})
        self.assertTrue(core.ollama_status()["need_choice"])
        self.assertIsNone(core.settings["model"])
        core, _, _ = make(GatedClient(models=[]), settings={"model": None})
        self.assertTrue(core.ollama_status()["none_installed"])
        c = GatedClient()
        c.list_error = "Tidak bisa terhubung ke Ollama"
        core, _, _ = make(c)
        st = core.ollama_status()
        self.assertFalse(st["ok"])
        self.assertIn("Ollama", st["error"])
        self.assertFalse(core.ollama_status().get("ok"))

    def test_set_model_validates_and_persists(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "c.json"
            core, _, _ = make(GatedClient(models=["a", "b"]), config_file=path)
            core.set_model("b")
            self.assertEqual(core.settings["model"], "b")
            self.assertEqual(json.loads(path.read_text())["model"], "b")
            with self.assertRaises(Invalid):
                core.set_model("tidak-ada")
            with self.assertRaises(Invalid):
                core.set_model("")

    def test_settings_validation_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "sub" / "c.json"
            core, _, _ = make(config_file=path)
            out = core.update_settings({"num_ctx": 3072, "num_predict": 200, "no_think": True})
            self.assertEqual((out["num_ctx"], out["num_predict"], out["no_think"]), (3072, 200, True))
            saved, notes = cfg.load(path)
            self.assertEqual((saved["num_ctx"], saved["num_predict"], saved["no_think"]), (3072, 200, True))
            self.assertNotIn("model", saved)  # CLI/ambient tidak ikut tersimpan
            self.assertEqual(notes, [])
            for bad in ({"endpoint": "http://example.com:11434"}, {"endpoint": "https://127.0.0.1"}, {"num_ctx": 100},
                        {"num_predict": 3000}, {"num_ctx": "4096"}, {"bogus": 1}, {"no_think": "ya"}, {"num_predict": True}):
                with self.assertRaises(Invalid, msg=str(bad)):
                    core.update_settings(bad)
            self.assertEqual(core.settings["num_ctx"], 3072)  # gagal validasi tidak mengubah apa pun

    def test_settings_apply_to_next_cycle(self):
        core, _, client = make()
        core.update_settings({"num_predict": 128})
        core.send("x")
        wait_done(core)
        self.assertEqual([c["num_predict"] for c in client.calls], [128] * 6 + [384])  # tahap C: batas 3x

    def test_config_load_tolerates_bad_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "c.json"
            p.write_text("{bukan json")
            self.assertEqual(cfg.load(p)[0], {})
            self.assertTrue(cfg.load(p)[1])
            p.write_text(json.dumps({"num_ctx": 5, "endpoint": "http://127.0.0.1:1", "x": 1}))
            data, notes = cfg.load(p)
            self.assertEqual(data, {"endpoint": "http://127.0.0.1:1"})
            self.assertEqual(len(notes), 2)
            self.assertEqual(cfg.load(pathlib.Path(tmp) / "tidak-ada.json"), ({}, []))


if __name__ == "__main__":
    unittest.main()
