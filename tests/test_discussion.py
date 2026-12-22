import unittest

from fakes import FakeClient, Recorder

from magi.discussion import Discussion, PromptTooLong
from magi.personas import load_personas
import sqlite3

from magi.store import COMPLETED, FAILED, INTERRUPTED, STOPPED, Store

PERSONAS = load_personas()
NAMES = [p.name for p in PERSONAS]


def who(call):
    """Nama persona pemilik panggilan, dari system prompt."""
    return next(n for n in NAMES if f"Kamu adalah {n}," in call["system"])


def make(client=None, **kw):
    store = Store(":memory:")
    client = client or FakeClient(reply=lambda s, u, n: f"OPINI-{n} dari agen")
    kw.setdefault("synthesis", False)  # helper ini menguji tahap A/B; tahap C diuji di test_synthesis.py
    d = Discussion(store, client, PERSONAS, "model-uji", observer=kw.pop("observer", None), **kw)
    return store, client, d


class DiscussionTests(unittest.TestCase):
    def test_six_calls_sequential_and_completed(self):
        store, client, d = make()
        sid = store.create_session()
        res = d.run_cycle(sid, "Haruskah saya pindah kerja?")
        self.assertEqual(res.status, COMPLETED)
        self.assertEqual(len(client.calls), 6)
        self.assertEqual(client.max_active, 1)  # tidak pernah ada dua stream aktif
        self.assertEqual(client.closed, 6)

    def test_stage_a_does_not_see_other_opinions(self):
        store, client, d = make()
        d.run_cycle(store.create_session(), "pertanyaan uji")
        for call in client.calls[:3]:
            self.assertNotIn("OPINI-", call["user"])
            self.assertNotIn("PENDAPAT AWAL SIKLUS INI", call["user"])
        # pendapat tahap A dari panggilan ke-n tidak muncul di prompt tahap A berikutnya
        self.assertEqual(len({who(c) for c in client.calls[:3]}), 3)

    def test_stage_b_all_get_same_three_opinions(self):
        store, client, d = make()
        d.run_cycle(store.create_session(), "pertanyaan uji")
        marker = "=== PENDAPAT AWAL SIKLUS INI"
        end = "=== TUGAS: TAHAP B"
        blocks = [c["user"].split(marker)[1].split(end)[0] for c in client.calls[3:]]
        self.assertEqual(len(set(blocks)), 1)
        for n in range(3):
            self.assertIn(f"OPINI-{n} dari agen", blocks[0])
        for name in NAMES:
            self.assertIn(f'<kutipan pembicara="{name}" tahap="A">', blocks[0])
        # tanggapan tahap B tidak diteruskan ke agen berikutnya di tahap B
        for c in client.calls[3:]:
            for n in range(3, 6):
                self.assertNotIn(f"OPINI-{n} dari agen", c["user"])

    def test_attribution_and_order_rotation(self):
        store, client, d = make()
        sid = store.create_session()
        d.run_cycle(sid, "satu")
        d.run_cycle(sid, "dua")
        c1, c2 = store.get_cycles(sid)
        order = lambda c: [r.agent for r in c.responses if r.stage == "A"]
        self.assertNotEqual(order(c1)[0], order(c2)[0])
        for c, base in ((c1, 0), (c2, 6)):
            for r in c.responses:
                call = client.calls[base + r.position]
                self.assertEqual(who(call), r.agent)
                self.assertEqual(r.content, f"OPINI-{base + r.position} dari agen")

    def test_agent_memory_and_session_separation(self):
        store, client, d = make()
        s1, s2 = store.create_session(), store.create_session()
        d.run_cycle(s1, "RAHASIA-SESI-SATU")
        n = len(client.calls)
        d.run_cycle(s1, "lanjutan")
        second = client.calls[n:]
        for c in second:
            self.assertIn("RAHASIA-SESI-SATU", c["user"])
            self.assertIn("<kutipan pembicara=", c["user"])  # riwayat berlabel pembicara
        # agen melihat pendapatnya sendiri sebelumnya berlabel, bukan milik agen lain sebagai miliknya
        first_agent = who(second[0])
        own = [r.content for r in store.get_cycles(s1)[0].responses if r.agent == first_agent and r.stage == "A"][0]
        self.assertIn(f'<kutipan pembicara="{first_agent}" tahap="A" milikmu="ya">\n{own}\n</kutipan>', second[0]["user"])
        n = len(client.calls)
        d.run_cycle(s2, "sesi dua")
        for c in client.calls[n:]:
            self.assertNotIn("RAHASIA-SESI-SATU", c["user"])
        self.assertEqual(len(store.get_cycles(s2)), 1)

    def test_save_and_reload(self):
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "x" / "m.db"
            s = Store(path)
            client = FakeClient()
            d = Discussion(s, client, PERSONAS, "m", synthesis=False)
            sid = s.create_session()
            d.run_cycle(sid, "simpan ini")
            s.close()
            s2 = Store(path)
            cycles = s2.get_cycles(sid)
            self.assertEqual(len(cycles), 1)
            self.assertEqual(cycles[0].user_message, "simpan ini")
            self.assertEqual(len(cycles[0].responses), 6)
            self.assertEqual(cycles[0].model, "m")
            self.assertEqual([r.position for r in cycles[0].responses], list(range(6)))
            self.assertEqual(s2.list_sessions()[0]["cycles"], 1)
            s2.close()

    def test_failure_midway_keeps_complete_and_marks_failed(self):
        store, client, d = make(FakeClient(fail_at=4))
        sid = store.create_session()
        res = d.run_cycle(sid, "x")
        self.assertEqual(res.status, FAILED)
        self.assertEqual(len(client.calls), 5)  # tidak lanjut, tidak mengulang diam-diam
        c = store.get_cycles(sid)[0]
        self.assertEqual(c.status, FAILED)
        self.assertEqual(len(c.responses), 4)

    def test_partial_response_is_not_stored(self):
        rec = Recorder()
        store, client, d = make(FakeClient(partial_then_error_at=1), observer=rec)
        sid = store.create_session()
        res = d.run_cycle(sid, "x")
        self.assertEqual(res.status, FAILED)
        c = store.get_cycles(sid)[0]
        self.assertEqual(len(c.responses), 1)  # hanya respons pertama yang lengkap
        failed_agent = rec.events[-1][1]  # event terakhir: abort milik agen kedua
        self.assertEqual(rec.events[-1][0], "abort")
        self.assertNotEqual(failed_agent, c.responses[0].agent)
        self.assertNotIn(("done", failed_agent, "A"), rec.events)
        self.assertNotIn(failed_agent, [r.agent for r in c.responses])

    def test_ctrl_c_stops_cycle(self):
        store, client, d = make(FakeClient(interrupt_at=2))
        sid = store.create_session()
        res = d.run_cycle(sid, "x")
        self.assertEqual(res.status, STOPPED)
        self.assertEqual(len(client.calls), 3)  # giliran berikutnya tidak berjalan
        self.assertEqual(client.closed, 3)  # stream ditutup
        c = store.get_cycles(sid)[0]
        self.assertEqual(c.status, STOPPED)
        self.assertEqual(len(c.responses), 2)
        # kontrol kembali: siklus baru bisa jalan
        self.assertEqual(Discussion(store, FakeClient(), PERSONAS, "m", synthesis=False).run_cycle(sid, "lagi").status, COMPLETED)

    def test_empty_response_fails(self):
        store, client, d = make(FakeClient(reply=lambda s, u, n: ""))
        res = d.run_cycle(store.create_session(), "x")
        self.assertEqual(res.status, FAILED)

    def test_running_cycle_marked_interrupted_on_reopen(self):
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "m.db"
            s = Store(path)
            sid = s.create_session()
            s.start_cycle(sid, "menggantung", "m")  # tidak pernah selesai (proses mati)
            s.close()
            s2 = Store(path)
            self.assertEqual(s2.interrupted_on_open, 1)
            self.assertEqual(s2.get_cycles(sid)[0].status, INTERRUPTED)

    def test_too_long_input_is_rejected_clearly(self):
        store, client, d = make(num_ctx=1024, num_predict=220)
        sid = store.create_session()
        with self.assertRaises(PromptTooLong) as cm:
            d.run_cycle(sid, "kata " * 2000)
        self.assertIn("--ctx", str(cm.exception))
        self.assertEqual(client.calls, [])  # tidak ada panggilan model
        self.assertEqual(store.get_cycles(sid), [])  # tidak ada siklus palsu

    def test_tiny_context_error_blames_context_not_message(self):
        store, client, d = make(num_ctx=1024, num_predict=220)
        with self.assertRaises(PromptTooLong) as cm:
            d.run_cycle(store.create_session(), "pendek")
        self.assertIn("terlalu kecil untuk profil", str(cm.exception))
        self.assertEqual(client.calls, [])

    def test_default_context_fits_short_message_with_history_room(self):
        store, client, d = make()  # ctx 4096
        self.assertGreater(d._history_budget("Halo, pesan pendek."), 800)

    def test_history_trimmed_oldest_first_never_user_message(self):
        store, client, d = make(num_ctx=2048, num_predict=100)
        sid = store.create_session()
        for i in range(5):
            d.run_cycle(sid, f"PESAN-LAMA-{i} " + "isi " * 100)
        n = len(client.calls)
        latest = "PESAN-TERBARU " + "penting " * 50
        d.run_cycle(sid, latest)
        for c in client.calls[n:]:
            self.assertIn(latest.strip(), c["user"])  # pesan terbaru utuh
            self.assertNotIn("PESAN-LAMA-0", c["user"])  # yang tertua dibuang dulu
            self.assertLess(len(c["user"]) + len(c["system"]), 2048 * 3)


class TruncationTests(unittest.TestCase):
    def test_normal_stop_is_complete(self):
        store, client, d = make(FakeClient(reasons={i: "stop" for i in range(6)}))
        sid = store.create_session()
        self.assertEqual(d.run_cycle(sid, "x").status, COMPLETED)
        self.assertTrue(all(r.status == "complete" for r in store.get_cycles(sid)[0].responses))

    def test_truncated_in_stage_a_stops_cycle_and_is_marked(self):
        rec = Recorder()
        client = FakeClient(reply=lambda s, u, n: f"KALIMAT-{n} yang terpotong" if n == 1 else f"OPINI-{n} utuh", reasons={1: "length"})
        store, client, d = make(client, observer=rec, num_predict=200)
        sid = store.create_session()
        res = d.run_cycle(sid, "x")
        self.assertEqual(res.status, FAILED)
        self.assertIn("terpotong", res.error)
        self.assertIn("--num-predict=200", res.error)
        self.assertEqual(len(client.calls), 2)  # tahap B tidak berjalan, tidak ada retry
        self.assertTrue(all(c["num_predict"] == 200 for c in client.calls))  # batas tidak dinaikkan
        c = store.get_cycles(sid)[0]
        self.assertEqual(c.status, FAILED)
        self.assertEqual([r.status for r in c.responses], ["complete", "truncated"])
        self.assertEqual(c.responses[1].content, "KALIMAT-1 yang terpotong")  # tersimpan untuk pemeriksaan
        self.assertEqual(rec.events[-1][0], "truncated")
        self.assertNotIn(("done", rec.events[-1][1], "A"), rec.events)
        self.assertIsNone(c.get(c.responses[1].agent, "A"))  # bukan pendapat lengkap

    def test_truncated_in_stage_b_stops_remaining_agents(self):
        store, client, d = make(FakeClient(reasons={4: "length"}))
        sid = store.create_session()
        res = d.run_cycle(sid, "x")
        self.assertEqual(res.status, FAILED)
        self.assertEqual(len(client.calls), 5)
        self.assertEqual([r.status for r in store.get_cycles(sid)[0].responses], ["complete"] * 4 + ["truncated"])

    def test_truncated_text_never_reaches_later_prompts(self):
        client = FakeClient(reply=lambda s, u, n: "TEKS-TERPOTONG-RAHASIA" if n == 4 else f"OPINI-{n} utuh", reasons={4: "length"})
        store, client, d = make(client)
        sid = store.create_session()
        d.run_cycle(sid, "pertama")
        n = len(client.calls)
        d2 = Discussion(store, client, PERSONAS, "model-uji", synthesis=False)
        d2.run_cycle(sid, "kedua")
        for c in client.calls[n:]:
            self.assertNotIn("TEKS-TERPOTONG-RAHASIA", c["user"])

    def test_empty_with_length_fails_and_stores_nothing(self):
        store, client, d = make(FakeClient(reply=lambda s, u, n: "", reasons={0: "length"}))
        sid = store.create_session()
        res = d.run_cycle(sid, "x")
        self.assertEqual(res.status, FAILED)
        self.assertIn("kosong", res.error)
        self.assertIn("--no-think", res.error)
        self.assertEqual(store.get_cycles(sid)[0].responses, [])
        self.assertEqual(len(client.calls), 1)

    def test_old_database_is_migrated(self):
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "lama.db"
            db = sqlite3.connect(path)
            db.executescript("""
                CREATE TABLE sessions(id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL);
                CREATE TABLE cycles(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL, seq INTEGER NOT NULL,
                  user_message TEXT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL, error TEXT, started_at TEXT NOT NULL,
                  finished_at TEXT, UNIQUE(session_id, seq));
                CREATE TABLE responses(id INTEGER PRIMARY KEY AUTOINCREMENT, cycle_id INTEGER NOT NULL, agent TEXT NOT NULL,
                  stage TEXT NOT NULL, position INTEGER NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL);
                INSERT INTO sessions VALUES (1,'t');
                INSERT INTO cycles VALUES (1,1,1,'halo','m','completed',NULL,'t','t');
                INSERT INTO responses VALUES (1,1,'REI','A',0,'jawaban lama','t');
            """)
            db.commit()
            db.close()
            s = Store(path)
            r = s.get_cycles(1)[0].responses[0]
            self.assertEqual((r.content, r.status), ("jawaban lama", "complete"))
            s.add_response(1, "REI", "B", 1, "potong", "truncated")
            s.close()
            s = Store(path)  # buka ulang: migrasi idempoten
            self.assertEqual([x.status for x in s.get_cycles(1)[0].responses], ["complete", "truncated"])


if __name__ == "__main__":
    unittest.main()
