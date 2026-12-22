import sqlite3
import tempfile
import unittest
from pathlib import Path

from fakes import FakeClient, Recorder
from magi import prompts
from magi.discussion import Discussion, PromptTooLong
from magi.personas import load_personas
from magi.store import COMPLETED, FAILED, R_COMPLETE, R_TRUNCATED, STOPPED, Store

PERSONAS = load_personas()
NAMES = [p.name for p in PERSONAS]


def run(client=None, text="Haruskah aku ambil tawaran kerja ini?", store=None, **kw):
    store = store or Store(":memory:")
    client = client or FakeClient(reply=lambda s, u, n: f"respons nomor {n} isi cukup")
    d = Discussion(store, client, PERSONAS, "m", observer=kw.pop("observer", None), **kw)
    sid = kw.get("sid") or store.create_session()
    res = d.run_cycle(sid, text)
    return store, client, sid, res


class SevenCallFlow(unittest.TestCase):
    def test_seven_sequential_calls_and_separate_synthesis(self):
        rec = Recorder()
        store, client, sid, res = run(observer=rec)
        self.assertEqual(res.status, COMPLETED)
        self.assertEqual(len(client.calls), 7)
        self.assertEqual(client.max_active, 1)  # tidak paralel
        c = store.get_cycles(sid)[0]
        self.assertEqual(len(c.responses), 6)  # sintesis BUKAN respons persona
        self.assertEqual(c.synthesis.status, R_COMPLETE)
        self.assertEqual(c.synthesis.content, "respons nomor 6 isi cukup")
        self.assertEqual([e for e in rec.events if e[0] == "stage"], [("stage", "A"), ("stage", "B"), ("stage", "C")])

    def test_synthesis_is_fresh_request_without_persona_identity(self):
        store, client, sid, _ = run()
        call = client.snapshots[6]
        self.assertEqual([m["role"] for m in call], ["system", "user"])
        for n in NAMES:
            self.assertNotIn(f"Kamu adalah {n}", call[0]["content"])
            self.assertNotIn(n, call[0]["content"])  # sistem sintesis tidak menyebut persona
        self.assertEqual(call[0]["content"], prompts.synth_system_prompt())
        user = call[1]["content"]
        self.assertIn("Haruskah aku ambil tawaran kerja ini?", user)
        for i in range(6):  # keenam respons lengkap hadir sebagai data berlabel
            self.assertIn(f"respons nomor {i} isi cukup", user)
        self.assertEqual(user.count("<kutipan "), 6)
        self.assertEqual(client.calls[6]["num_predict"], 660)

    def test_no_synthesis_after_failed_stage_a_or_b(self):
        for fail in (1, 4, 5):
            store, client, sid, res = run(FakeClient(fail_at=fail))
            self.assertEqual(res.status, FAILED)
            self.assertEqual(len(client.calls), fail + 1)  # tidak ada panggilan sesudah kegagalan
            self.assertIsNone(store.get_cycles(sid)[0].synthesis)

    def test_no_synthesis_after_truncated_response(self):
        store, client, sid, res = run(FakeClient(reasons={4: "length"}))
        self.assertEqual(res.status, FAILED)
        self.assertEqual(len(client.calls), 5)
        c = store.get_cycles(sid)[0]
        self.assertIsNone(c.synthesis)
        self.assertEqual(c.responses[-1].status, R_TRUNCATED)

    def test_synthesis_failure_keeps_six_responses_and_marks_cycle_failed(self):
        store, client, sid, res = run(FakeClient(fail_at=6))
        self.assertEqual(res.status, FAILED)  # tidak dilaporkan sukses penuh
        c = store.get_cycles(sid)[0]
        self.assertEqual(len([r for r in c.responses if r.status == R_COMPLETE]), 6)
        self.assertIsNone(c.synthesis)

    def test_truncated_synthesis_is_stored_as_truncated_and_cycle_fails(self):
        store, client, sid, res = run(FakeClient(reasons={6: "length"}))
        self.assertEqual(res.status, FAILED)
        self.assertIn("Jawaban akhir terpotong", res.error)
        c = store.get_cycles(sid)[0]
        self.assertEqual(c.synthesis.status, R_TRUNCATED)
        self.assertEqual(len(c.responses), 6)

    def test_cancel_and_stream_cut_during_synthesis(self):
        store, client, sid, res = run(FakeClient(interrupt_at=6))
        self.assertEqual(res.status, STOPPED)
        self.assertIsNone(store.get_cycles(sid)[0].synthesis)  # parsial tidak disimpan
        self.assertEqual(len(store.get_cycles(sid)[0].responses), 6)
        store, client, sid, res = run(FakeClient(partial_then_error_at=6))
        self.assertEqual(res.status, FAILED)
        self.assertIsNone(store.get_cycles(sid)[0].synthesis)

    def test_reload_does_not_duplicate_synthesis(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.db"
            store, _, sid, _ = run(store=Store(path))
            cid = store.get_cycles(sid)[0].id
            self.assertFalse(store.add_synthesis(cid, "salinan kedua"))  # penyimpanan ulang diabaikan
            store.close()
            s2 = Store(path)
            c = s2.get_cycles(sid)[0]
            self.assertEqual(c.synthesis.content, "respons nomor 6 isi cukup")
            self.assertEqual(s2.db.execute("SELECT COUNT(*) FROM syntheses").fetchone()[0], 1)
            s2.close()

    def test_mandatory_input_that_does_not_fit_stops_with_explanation(self):
        d = Discussion(Store(":memory:"), FakeClient(), PERSONAS, "m", num_ctx=2048, num_predict=220)
        with self.assertRaises(PromptTooLong):
            d.check_fits("kata " * 400)
        # sintesis mati: pesan yang sama tidak diperiksa terhadap tahap C
        d2 = Discussion(Store(":memory:"), FakeClient(), PERSONAS, "m", num_ctx=4096, synthesis=False)
        d2.check_fits("pesan biasa")


class OldDatabase(unittest.TestCase):
    def test_migration_from_v03_schema_is_idempotent_and_keeps_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.db"
            db = sqlite3.connect(path)
            db.executescript("""
CREATE TABLE sessions(id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL);
CREATE TABLE cycles(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL, seq INTEGER NOT NULL, user_message TEXT NOT NULL,
  model TEXT NOT NULL, status TEXT NOT NULL, error TEXT, started_at TEXT NOT NULL, finished_at TEXT, UNIQUE(session_id, seq));
CREATE TABLE responses(id INTEGER PRIMARY KEY AUTOINCREMENT, cycle_id INTEGER NOT NULL, agent TEXT NOT NULL, stage TEXT NOT NULL,
  position INTEGER NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL);
INSERT INTO sessions VALUES (1,'2026-01-01T00:00:00+00:00');
INSERT INTO cycles VALUES (1,1,1,'pesan lama','m','completed',NULL,'2026-01-01T00:00:00+00:00','2026-01-01T00:01:00+00:00');
INSERT INTO responses VALUES (1,1,'SHINJI','A',0,'isi lama','2026-01-01T00:00:10+00:00');
""")
            db.commit()
            db.close()
            for _ in range(2):  # dibuka dua kali: idempoten
                s = Store(path)
                cs = s.get_cycles(1)
                self.assertEqual((cs[0].user_message, cs[0].responses[0].content, cs[0].responses[0].status), ("pesan lama", "isi lama", "complete"))
                self.assertIsNone(cs[0].synthesis)  # sesi lama tetap tanpa sintesis
                self.assertEqual(s.list_memories(), [])
                s.close()
            # melanjutkan sesi lama menghasilkan 7 panggilan dan tidak menyintesis siklus lama
            s = Store(path)
            client = FakeClient()
            d = Discussion(s, client, PERSONAS, "m")
            self.assertEqual(d.run_cycle(1, "lanjut").status, COMPLETED)
            cs = s.get_cycles(1)
            self.assertIsNone(cs[0].synthesis)
            self.assertIsNotNone(cs[1].synthesis)
            self.assertEqual(len(client.calls), 7)
            s.close()


if __name__ == "__main__":
    unittest.main()
