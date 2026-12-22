"""Invarian fungsional tambahan (stabilisasi). Menguji MEKANISME, bukan kepatuhan model."""
import unittest

from fakes import FakeClient
from magi.discussion import Discussion
from magi.personas import load_personas
from magi.store import COMPLETED, FAILED, R_COMPLETE, R_TRUNCATED, STOPPED, Store

PERSONAS = load_personas()
NAMES = [p.name for p in PERSONAS]


def mk(client=None, **kw):
    store = Store(":memory:")
    client = client or FakeClient(reply=lambda s, u, n: f"isi-respons-{n} lengkap sekali")
    return store, client, Discussion(store, client, PERSONAS, "m", **kw), store.create_session()


class Sintesis(unittest.TestCase):
    def test_sintesis_siklus_dua_hanya_memuat_respons_siklus_dua(self):
        store, client, d, sid = mk()
        d.run_cycle(sid, "pesan satu")
        d.run_cycle(sid, "pesan dua")
        synth2 = client.calls[-1]["user"]  # panggilan ke-14
        self.assertEqual(synth2.count("<kutipan "), 6)
        for n in range(0, 7):  # respons siklus 1 (isi-respons-0..6) tidak boleh ada sebagai kutipan agen
            self.assertNotIn(f"isi-respons-{n} lengkap", synth2)
        for n in range(7, 13):
            self.assertIn(f"isi-respons-{n} lengkap", synth2)
        self.assertIn("pesan satu", synth2)  # hanya sebagai pesan pengguna sebelumnya

    def test_sintesis_tidak_memuat_respons_terpotong_siklus_gagal_sebelumnya(self):
        client = FakeClient(reasons={4: "length"})
        store, _, d, sid = mk(client)
        self.assertEqual(d.run_cycle(sid, "satu").status, FAILED)
        client.reasons = {}
        res = d.run_cycle(sid, "dua")
        self.assertEqual(res.status, COMPLETED)
        synth = client.calls[-1]["user"]
        trunc = [r.content for r in store.get_cycles(sid)[0].responses if r.status == R_TRUNCATED][0]
        self.assertNotIn(trunc, synth)
        self.assertTrue(all(trunc not in c["user"] for c in client.calls[5:]))


class Pembatalan(unittest.TestCase):
    def test_batal_di_tiap_panggilan_tidak_menyisakan_parsial_atau_sintesis(self):
        for k in range(7):
            store, client, d, sid = mk(FakeClient(interrupt_at=k))
            res = d.run_cycle(sid, "pesan")
            c = store.get_cycles(sid)[0]
            self.assertEqual(res.status, STOPPED, k)
            self.assertEqual(len(c.responses), min(k, 6), k)  # hanya respons yang lengkap sebelum titik batal
            self.assertTrue(all(r.status == R_COMPLETE for r in c.responses), k)
            self.assertIsNone(c.synthesis, k)
            auto = [m for m in store.list_memories() if m.auto]
            self.assertEqual(len(auto), max(0, k - 3), k)  # catatan posisi hanya dari respons B yang lengkap

    def test_kegagalan_di_tiap_panggilan_menghentikan_urutan(self):
        for k in range(7):
            store, client, d, sid = mk(FakeClient(fail_at=k))
            self.assertEqual(d.run_cycle(sid, "pesan").status, FAILED)
            self.assertEqual(len(client.calls), k + 1, k)
            self.assertIsNone(store.get_cycles(sid)[0].synthesis)


class Ingatan(unittest.TestCase):
    def test_catatan_tergantikan_dan_nonaktif_tidak_masuk_prompt(self):
        store, client, d, sid = mk()
        a = store.add_memory("note", "REI", "session", sid, "CATATAN-LAMA rencana biaya", "user")
        store.update_memory(a, status="superseded")
        store.add_memory("note", "REI", "session", sid, "CATATAN-AKTIF rencana biaya", "user")
        d.run_cycle(sid, "rencana biaya?")
        allp = " ".join(c["user"] for c in client.calls)
        self.assertNotIn("CATATAN-LAMA", allp)
        self.assertIn("CATATAN-AKTIF", allp)

    def test_pesan_terbaru_tidak_pernah_dipotong_walau_ingatan_dan_riwayat_besar(self):
        store, client, d, sid = mk(num_ctx=3072)
        for i in range(30):
            store.add_memory("fact", "shared", "global", None, f"fakta rencana biaya nomor {i} " * 12, "user")
        for t in range(4):
            d.run_cycle(sid, f"pesan rencana biaya {t} " + "isi " * 120)
        last = "pesan terakhir rencana biaya " + "isi " * 120 + "AKHIR"
        self.assertEqual(d.run_cycle(sid, last).status, COMPLETED)
        self.assertTrue(all("AKHIR" in c["user"] for c in client.calls[-7:]))


if __name__ == "__main__":
    unittest.main()
