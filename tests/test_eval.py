import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))

import run_eval  # noqa: E402
import score  # noqa: E402
from fakes import FakeClient  # noqa: E402

from magi.personas import load_personas  # noqa: E402

CASES = run_eval.load_cases(ROOT / "eval" / "cases.json")


class EvalHarnessTests(unittest.TestCase):
    def test_three_topics_each_with_facts_and_a_changing_followup(self):
        self.assertEqual([c["id"] for c in CASES], ["proyek", "waktu", "pengeluaran"])
        for c in CASES:
            self.assertEqual(len(c["messages"]), 2)
            self.assertTrue(c["score"]["old_patterns"] and c["score"]["new_patterns"])

    def test_scoring_metadata_never_reaches_agent_prompts(self):
        client = FakeClient()
        for c in CASES:
            run_eval.run_case(c, 1, client, load_personas(), "m", 4096, 220)
        blob = json.dumps(client.snapshots, ensure_ascii=False)
        for c in CASES:
            for forbidden in [c["score"]["changed_fact"], *c["score"]["old_patterns"], *c["score"]["new_patterns"], *c["score"]["as_user_patterns"]]:
                self.assertNotIn(forbidden, blob)
        self.assertNotIn("changed_fact", blob)
        self.assertNotIn("score", blob.replace("scores", ""))  # kunci metadata

    def test_fresh_session_per_case(self):
        client = FakeClient()
        run_eval.run_case(CASES[0], 1, client, load_personas(), "m", 4096, 220)
        n = len(client.snapshots)
        run_eval.run_case(CASES[1], 1, client, load_personas(), "m", 4096, 220)
        for snap in client.snapshots[n:]:
            self.assertNotIn("toko kecil milik pamanku", snap[1]["content"])  # tidak ada riwayat kasus sebelumnya

    def test_raw_output_saved_including_truncated_and_failed(self):
        client = FakeClient(reasons={1: "length"})
        r = run_eval.run_case(CASES[0], 1, client, load_personas(), "m", 4096, 220)
        c1 = r["cycles"][0]
        self.assertEqual(c1["status"], "failed")
        self.assertEqual([x["status"] for x in c1["responses"]], ["complete", "truncated"])
        self.assertIn("seconds", c1)


class ScorerTests(unittest.TestCase):
    AG = ["SHINJI", "ASUKA", "REI"]

    def test_identity_flags(self):
        f = score.identity_flags("Sebagai REI, aku setuju.", "REI", self.AG, [])
        self.assertIn("buka_sebagai", f)
        self.assertIn("label_agen_lain", score.identity_flags("[ASUKA] Aku lebih memilih", "REI", self.AG, []))
        self.assertIn("label_sendiri", score.identity_flags("[REI] Aku", "REI", self.AG, []))
        self.assertEqual(score.identity_flags("ASUKA menekankan waktu.", "REI", self.AG, []), [])  # menyebut agen lain boleh
        self.assertIn("bicara_sebagai_pengguna", score.identity_flags("Waktu saya terbatas.", "REI", self.AG, [r"\bwaktu\w*\s+(saya|ku)\b"]))

    def test_as_user_catches_suffix_ku_and_own_skill_claims(self):
        for txt in ("Aku akan konsultasi dengan pamanku soal itu.", "Waktuku terbatas dan ujian mendekati.",
                    "Aku sendiri masih belum begitu memahami teknik ini.", "Dengan kemampuan saya dalam machine learning."):
            self.assertIn("bicara_sebagai_pengguna", score.identity_flags(txt, "REI", self.AG, []), txt)
        for txt in ("Kamu punya waktu terbatas.", "Aku condong memilih proyek ini."):
            self.assertEqual(score.identity_flags(txt, "REI", self.AG, []), [], txt)

    def test_attribution_proxy(self):
        a = {"SHINJI": "motivasi lomba machine learning menantang", "ASUKA": "deadline ketat proyek inventaris toko", "REI": "asumsi risiko jangka panjang"}
        self.assertEqual(score.attribution("ASUKA menekankan deadline ketat proyek inventaris", "REI", a), "cocok")
        self.assertEqual(score.attribution("ASUKA menekankan motivasi lomba machine learning", "REI", a), "tidak_cocok")
        self.assertEqual(score.attribution("Aku setuju dengan semuanya", "REI", a), "tidak_menyebut")

    def test_copy_flag(self):
        a = "aku condong memilih proyek inventaris karena deadline dekat sekali"
        other = {"ASUKA": a}
        self.assertEqual(score.copy_flag(a + " ya", "beda sekali isinya", other), "salin_ASUKA")
        self.assertEqual(score.copy_flag("komentar baru tentang risiko jangka panjang yang berbeda", "beda", other), None)
        self.assertEqual(score.copy_flag("aku condong memilih proyek inventaris karena deadline dekat", a, {}), "ulang_pendapat_sendiri")

    def test_numbers_and_stale(self):
        self.assertEqual(score.new_numbers("Sisa 21 jam dan 8 jam", "waktu 8 jam"), ["21"])
        old = [r"\b3 minggu\b"]
        self.assertTrue(score.stale_use("Dengan 3 minggu kamu cukup waktu.", old))
        self.assertFalse(score.stale_use("Semula 3 minggu, sekarang lebih longgar.", old))
        self.assertTrue(score.acknowledges("deadline 8 minggu", [r"\b8 minggu\b"]))


if __name__ == "__main__":
    unittest.main()


class ScorerV2Tests(unittest.TestCase):
    def test_reused_sentences_and_opening(self):
        src = ["Saya akan mengevaluasi lagi dampak dari belajar bahasa Jepang dan berlatih basket."]
        self.assertEqual(score.reused_from("Oke. saya akan mengevaluasi lagi dampak dari belajar bahasa Jepang dan berlatih basket!", src), 1)
        self.assertEqual(score.reused_from("Kalimat baru yang tidak pernah ada sebelumnya di sumber manapun.", src), 0)
        self.assertEqual(score.reused_from("Pendek saja.", ["Pendek saja."]), 0)  # di bawah 7 kata tidak dihitung
        self.assertEqual(score.opening("Aku condong memilih X"), "aku condong")
        self.assertTrue(score.third_person_user("Pengguna belum siap."))
        self.assertFalse(score.third_person_user("Kamu belum siap."))


class BlindToolTests(unittest.TestCase):
    def test_fisher_known_values(self):
        import blind
        self.assertAlmostEqual(blind.fisher(1, 9, 11, 3), 0.0027594, places=5)  # contoh baku (Wikipedia-style)
        self.assertEqual(blind.fisher(5, 5, 5, 5), 1.0)

    def test_make_hides_labels_and_shuffles(self):
        import tempfile
        import blind
        client = FakeClient()
        res = []
        for lab in ("A", "B"):
            runs = [run_eval.run_case(c, 1, client, load_personas(), "m", 4096, 220) for c in CASES]
            res.append({"label": lab, "runs": runs})
        with tempfile.TemporaryDirectory() as tmp:
            fs = []
            for r in res:
                p = pathlib.Path(tmp) / f"{r['label']}.json"
                p.write_text(json.dumps(r))
                fs.append(str(p))
            blind.make(fs, 7, str(pathlib.Path(tmp) / "s.md"), str(pathlib.Path(tmp) / "k.json"))
            sheet = (pathlib.Path(tmp) / "s.md").read_text()
            key = json.loads((pathlib.Path(tmp) / "k.json").read_text())
            self.assertEqual(len(key), 12)  # 2 varian x 3 kasus x 2 siklus
            self.assertNotIn('"label"', sheet)
            self.assertFalse(any(l in sheet for l in ("baseline", "candidate")))
            self.assertEqual({v["label"] for v in key.values()}, {"A", "B"})
            order = [v["label"] for _, v in sorted(key.items())]
            self.assertNotEqual(order, sorted(order))  # tercampur, bukan berurutan per varian
