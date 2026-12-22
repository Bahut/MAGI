"""Ketersediaan ingatan pada request: bedakan 'tidak ada yang berlaku di sesi ini' dari 'ada yang berlaku tetapi tidak dipilih'.
Menguji ISI REQUEST (mekanisme). Tidak membuktikan model berhenti mengarang."""
import unittest

from fakes import FakeClient
from magi import memory
from magi.discussion import Discussion
from magi.personas import load_personas
from magi.store import SHARED, Store

PERSONAS = load_personas()
PREF = "Aku lebih suka jawaban ringkas dengan nada formal."
ASK = "Gaya menjawab apa yang sudah kusimpan?"
NONE_APPLIES = "Tidak ada ingatan tersimpan yang berlaku di sesi ini"
NOT_SELECTED = "tetapi tidak ada yang dipilih untuk pesan ini"


def run(store=None, text=ASK, sid=None, **kw):
    store = store or Store(":memory:")
    client = FakeClient()
    kw.setdefault("memory_note", True)
    d = Discussion(store, client, PERSONAS, "m", **kw)
    sid = sid or store.create_session()
    d.run_cycle(sid, text)
    return store, client, sid


def user_prompts(client, stages="AB"):
    return [c["user"] for c in client.calls]


class Keadaan(unittest.TestCase):
    def test_tanpa_ingatan_menyatakan_tidak_ada_yang_berlaku_bukan_database_kosong(self):
        _, client, _ = run()
        for u in user_prompts(client):  # tahap A, B, dan sintesis
            self.assertIn(NONE_APPLIES, u)
            self.assertIn("jangan menyimpulkan bahwa tidak ada ingatan sama sekali", u)
            self.assertIn("Jangan mengarang isi ingatan", u)
            self.assertNotIn("<ingatan ", u)

    def test_ingatan_sesi_dan_lintas_sesi_terkirim_dengan_status(self):
        for scope in ("session", "global"):
            store = Store(":memory:")
            sid = store.create_session()
            mid = store.add_memory("fact", SHARED, scope, sid if scope == "session" else None, PREF, "user")
            _, client, _ = run(store, sid=sid if scope == "session" else store.create_session())
            for u in user_prompts(client):
                self.assertIn(f'<ingatan id="{mid}"', u, scope)
                self.assertIn("Hanya ingatan di atas yang tersedia", u, scope)
                self.assertNotIn(NONE_APPLIES, u, scope)

    def test_ingatan_dinonaktifkan_tidak_bocor_dan_dianggap_tidak_berlaku(self):
        store = Store(":memory:")
        mid = store.add_memory("fact", SHARED, "global", None, PREF, "user")
        store.update_memory(mid, status="superseded")
        _, client, _ = run(store)
        for u in user_prompts(client):
            self.assertNotIn("jawaban ringkas dengan nada", u)
            self.assertIn(NONE_APPLIES, u)

    def test_ada_yang_berlaku_tetapi_tidak_dipilih(self):
        store = Store(":memory:")
        store.add_memory("fact", SHARED, "global", None, "Aku alergi udang laut.", "user")
        _, client, _ = run(store, text="Bagaimana cara belajar integral?")
        for u in user_prompts(client):
            self.assertIn("Ada 1 ingatan tersimpan yang berlaku di sesi ini", u)
            self.assertIn(NOT_SELECTED, u)
            self.assertIn("Ini tidak berarti ingatan kosong", u)
            self.assertNotIn("alergi udang", u)  # isinya tidak diberikan
            self.assertNotIn(NONE_APPLIES, u)

    def test_sebagian_dipilih_menyebut_sisanya(self):
        store = Store(":memory:")
        store.add_memory("fact", SHARED, "global", None, "Gajiku Rp3.000.000 per bulan.", "user")
        store.add_memory("fact", SHARED, "global", None, "Aku alergi udang laut.", "user")
        _, client, _ = run(store, text="Berapa gaji bulan ini?")
        u = client.calls[0]["user"]
        self.assertIn("Gajiku Rp3.000.000", u)
        self.assertNotIn("alergi udang", u)
        self.assertIn("Ada 1 ingatan lain yang berlaku di sesi ini tetapi tidak dipilih", u)

    def test_catatan_agen_lain_tidak_dihitung_sebagai_berlaku(self):
        store = Store(":memory:")
        sid = store.create_session()
        store.add_memory("note", "REI", "session", sid, "RAHASIA-REI rencana", "user")
        _, client, _ = run(store, sid=sid, text="Bagaimana cara belajar integral?")
        for c in client.calls[:6]:
            who = [n for n in ("SHINJI", "ASUKA", "REI") if f"Kamu adalah {n}," in c["system"]][0]
            u = c["user"]
            if who == "REI":
                self.assertIn("Ada 1 ingatan tersimpan yang berlaku", u)
            else:
                self.assertIn(NONE_APPLIES, u)  # tidak membocorkan keberadaan catatan REI
            self.assertNotIn("RAHASIA-REI", u)
        self.assertIn(NONE_APPLIES, client.calls[6]["user"])  # sintesis hanya melihat ingatan bersama

    def test_tanpa_pemakaian_ingatan_tidak_ada_blok_sama_sekali(self):
        _, client, _ = run(use_memory=False)
        self.assertTrue(all("INGATAN" not in c["user"] for c in client.calls))

    def test_catatan_posisi_di_riwayat_tidak_dihitung_berlaku(self):
        store, client, sid = run(text="pesan pertama")
        c2 = FakeClient()
        Discussion(store, c2, PERSONAS, "m", memory_note=True).run_cycle(sid, "pesan kedua")
        # catatan posisi siklus 1 sudah tampil di riwayat -> tidak dihitung sebagai ingatan yang berlaku
        self.assertIn(NONE_APPLIES, c2.calls[0]["user"])

    def test_anggaran_sempit_tidak_merusak_pesan_terbaru(self):
        store = Store(":memory:")
        for i in range(25):
            store.add_memory("fact", SHARED, "global", None, f"fakta rencana biaya nomor {i} " * 10, "user")
        text = "rencana biaya " + "isi " * 150 + "AKHIR"
        _, client, _ = run(store, text=text, num_ctx=3072)
        self.assertTrue(all("AKHIR" in c["user"] for c in client.calls))


class PreferensiTanpaKataSama(unittest.TestCase):
    def test_preferensi_gaya_selalu_ikut_walau_pesan_tidak_berbagi_kata(self):
        store = Store(":memory:")
        mid = store.add_memory("fact", SHARED, "global", None, PREF, "user")
        _, client, _ = run(store, text="Bagaimana cara belajar integral?")
        self.assertTrue(all(f'<ingatan id="{mid}"' in c["user"] for c in client.calls))

    def test_fakta_biasa_yang_tidak_relevan_tetap_tidak_ikut(self):
        store = Store(":memory:")
        store.add_memory("fact", SHARED, "global", None, "Aku alergi udang laut.", "user")
        _, client, _ = run(store, text="Bagaimana cara belajar integral?")
        self.assertTrue(all("alergi udang" not in c["user"] for c in client.calls))

    def test_catatan_posisi_otomatis_tidak_dianggap_preferensi(self):
        from magi.store import Memory
        m = Memory(1, "note", "REI", "session", 1, "Aku lebih suka santai dan formal", "response", "cycle:1:B:REI", True, "active", "2026-01-01", "2026-01-01")
        self.assertFalse(memory.is_preference(m))


if __name__ == "__main__":
    unittest.main()


class CatatanMatiDefault(unittest.TestCase):
    def test_default_tidak_ada_catatan_status_tetapi_ingatan_tetap_terkirim(self):
        store = Store(":memory:")
        mid = store.add_memory("fact", SHARED, "global", None, PREF, "user")
        client = FakeClient()
        Discussion(store, client, PERSONAS, "m").run_cycle(store.create_session(), ASK)
        for c in client.calls:
            self.assertIn(f'<ingatan id="{mid}"', c["user"])
            self.assertNotIn("status request ini", c["user"])
        client = FakeClient()
