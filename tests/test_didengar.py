"""Permintaan 'didengarkan dulu': deteksi deterministik dan penerapannya pada tahap A, B, dan sintesis.
Menguji ISI PROMPT (mekanisme); kepatuhan model dinilai terpisah (EVALUATION.md)."""
import unittest

from fakes import FakeClient
from magi import kinds, prompts
from magi.discussion import Discussion
from magi.personas import load_personas
from magi.store import Store

PERSONAS = load_personas()
YA = [
    "Aku sedih hasil lomba cuma juara tiga, padahal sudah berlatih keras.\nAku mau didengarkan dulu, tolong jangan langsung beri rencana.",
    "Aku capek. Aku cuma mau didengarkan dulu.",
    "Tolong dengerin aku aja, aku nggak butuh solusi.",
    "Jangan beri saran dulu ya, aku cuma mau cerita.",
    "Aku mau curhat aja soal kerjaan.",
    "Boleh didengar dulu? Jangan langsung kasih solusi.",
    "Aku tidak perlu nasihat, cukup dengarkan aku.",
]
TIDAK = [
    "Tolong beri saran soal skripsiku.",
    "Aku nggak mau berutang, bisa beli laptop?",
    "Aku tidak perlu laptop baru, perbaikan saja.",
    "Dengar-dengar harga naik bulan depan.",
    "Jangan beri tahu orang lain soal ini.",
    "Berapa 3.000.000 dikurangi 1.000.000?",
    "Aku mendengar kabar buruk dari teman.",
    "Langkah mana yang menurutmu paling wajar?",
]


class Deteksi(unittest.TestCase):
    def test_tabel(self):
        for t in YA:
            self.assertTrue(kinds.wants_listening(t), t)
        for t in TIDAK:
            self.assertFalse(kinds.wants_listening(t), t)

    def test_permintaan_eksplisit_menjadikan_pesan_curhat_walau_kata_emosi_tak_dikenal(self):
        self.assertEqual(kinds.classify("Aku mau didengerin dulu soal rapat tadi."), kinds.CURHAT)

    def test_mode_mendengar_bertahan_di_sesi_kecuali_pesan_terbaru_meminta_saran(self):
        prev = ["Aku mau didengarkan dulu, tolong jangan langsung beri rencana."]
        self.assertTrue(kinds.listening_mode("Temanku dapat 90 dan aku jadi makin minder.", prev))
        self.assertFalse(kinds.listening_mode("Tolong kasih saran sekarang, aku minder.", prev))  # permintaan terbaru menang
        self.assertFalse(kinds.listening_mode("Berapa gaji bersih dari Rp5.000.000 - Rp500.000?", prev))  # bukan curhat: tidak terbawa
        self.assertFalse(kinds.listening_mode("Temanku dapat 90 dan aku jadi makin minder.", ["halo"]))


class Prompt(unittest.TestCase):
    def test_tahap_a_b_dan_sintesis_memuat_instruksi_tanpa_saran(self):
        a = prompts.stage_a_prompt("", "pesan", "", "curhat", "", True)
        b = prompts.stage_b_prompt("", "pesan", "OP", "REI", "", "curhat", "", True)
        s = prompts.synth_prompt("", "", "pesan", "A", "B", "", True)
        for t in (a, b, s):
            self.assertIn("meminta didengarkan dulu", t)
            self.assertIn("jangan", t.lower())
        self.assertIn("jangan memberi saran, langkah, atau rencana", a.lower())
        self.assertIn("jangan menambah saran, langkah, atau rencana", b.lower())
        self.assertIn("jangan memberi saran, langkah, atau rencana", s.lower())
        self.assertNotIn("meminta didengarkan dulu", prompts.synth_prompt("", "", "pesan", "A", "B"))

    def test_tahap_a_curhat_biasa_tidak_lagi_mewajibkan_saran_atau_pertanyaan(self):
        a = prompts.stage_a_prompt("", "pesan", "", "curhat")
        self.assertNotIn("Tutup dengan satu hal kecil", a)
        self.assertNotIn("satu pertanyaan lembut", a)
        self.assertIn("tidak wajib", a)

    def test_frasa_kepemilikan_perasaan_dipertahankan(self):
        # Mengganti 'penulis pesan' menaikkan salah-alamat/suara pengguna di evaluasi (EVALUATION.md section 17): sengaja dikembalikan.
        for t in (prompts.stage_b_prompt("", "p", "OP", "REI", "", "curhat"), prompts.stage_b_prompt("", "p", "OP", "REI", "", "curhat", "", True)):
            self.assertIn("milik penulis pesan, bukan milik pembicara lain", t)

    def test_jenis_lain_tidak_berubah_oleh_flag(self):
        for k in ("umum", "keputusan", "fakta", "ide"):
            self.assertEqual(prompts.stage_a_prompt("", "p", "", k, "", True), prompts.stage_a_prompt("", "p", "", k))
            self.assertEqual(prompts.stage_b_prompt("", "p", "OP", "REI", "", k, "", True), prompts.stage_b_prompt("", "p", "OP", "REI", "", k))


class Payload(unittest.TestCase):
    def run_msgs(self, msgs, listen=True):
        store = Store(":memory:")
        client = FakeClient()
        d = Discussion(store, client, PERSONAS, "m", listen_prompts=listen)
        sid = store.create_session()
        sizes = []
        for m in msgs:
            n = len(client.calls)
            d.run_cycle(sid, m)
            sizes.append(client.calls[n:])
        return sizes

    def test_ketujuh_request_memuat_instruksi_dan_pesan_pengguna_utuh(self):
        (calls,) = self.run_msgs([YA[0]])
        self.assertEqual(len(calls), 7)
        for c in calls:
            self.assertIn("meminta didengarkan dulu", c["user"])
            self.assertIn("didengarkan dulu, tolong jangan langsung beri rencana", c["user"])  # pesan asli tetap utuh
        self.assertNotIn("Tutup dengan satu hal kecil", " ".join(c["user"] for c in calls))

    def test_permintaan_terbawa_ke_pesan_curhat_berikutnya_tetapi_tidak_ke_pertanyaan_fakta(self):
        c1, c2, c3 = self.run_msgs([YA[0], "Temanku dapat 90 dan aku jadi makin minder.", "Berapa 1.000.000 - 400.000?"])
        self.assertTrue(all("meminta didengarkan dulu" in c["user"] for c in c2))
        self.assertTrue(all("meminta didengarkan dulu" not in c["user"] for c in c3))

    def test_tanpa_permintaan_tidak_ada_instruksi(self):
        (calls,) = self.run_msgs(["Aku sedih nilai ujianku cuma 70."])
        self.assertTrue(all("meminta didengarkan dulu" not in c["user"] for c in calls))


if __name__ == "__main__":
    unittest.main()


class DefaultMati(unittest.TestCase):
    def test_default_tidak_memakai_varian_didengarkan(self):
        store, client = Store(":memory:"), FakeClient()
        Discussion(store, client, PERSONAS, "m").run_cycle(store.create_session(), YA[0])
        self.assertTrue(all("meminta didengarkan dulu" not in c["user"] for c in client.calls))
        self.assertTrue(all("Tutup dengan satu hal kecil" not in c["user"] for c in client.calls))
