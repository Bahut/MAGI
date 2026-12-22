import unittest

from magi.kinds import CURHAT, FAKTA, IDE, KEPUTUSAN, UMUM, classify


class KindTests(unittest.TestCase):
    def test_examples(self):
        cases = {
            "Aku sedih banget, nilai ujianku cuma 70 padahal sudah belajar seminggu.": CURHAT,
            "Temanku dapat 90 dan aku jadi makin minder.": CURHAT,
            "Berapa 1.250.000 dikurangi 480.000, apakah cukup untuk kos Rp900.000?": FAKTA,
            "Siapa yang menemukan penisilin?": FAKTA,
            "Aku dapat dua tawaran, A atau B. Mana yang lebih menguntungkan?": KEPUTUSAN,
            "Aku punya dua pilihan: membangun aplikasi inventaris atau meneliti sentimen. Mana yang sebaiknya kupilih?": KEPUTUSAN,
            "Aku ingin beli headphone Rp800.000, bisa tidak bulan ini?": KEPUTUSAN,
            "Aku punya ide membuat aplikasi pencatat utang teman untuk anak kos.": IDE,
            "Halo": UMUM,
            "": UMUM,
        }
        for text, want in cases.items():
            self.assertEqual(classify(text), want, text)

    def test_emotion_wins_ties_over_decision(self):
        self.assertEqual(classify("Aku kecewa dan sedih, haruskah aku menyerah atau lanjut?"), CURHAT)

    def test_deterministic_and_total(self):
        for t in ("???", "123", "a" * 5000, "Rp 3.000.000 - 1.000.000"):
            self.assertEqual(classify(t), classify(t))
            self.assertIn(classify(t), {CURHAT, FAKTA, KEPUTUSAN, IDE, UMUM})


if __name__ == "__main__":
    unittest.main()


class LabeledSetTests(unittest.TestCase):
    """Set berlabel mandiri (eval/kinds_labeled.json, ditulis tanpa melihat keluaran model)."""

    def test_recall_and_false_positives(self):
        import json
        from pathlib import Path

        items = json.loads((Path(__file__).resolve().parents[1] / "eval" / "kinds_labeled.json").read_text(encoding="utf-8"))["items"]
        pos = [i["text"] for i in items if i["curhat"]]
        neg = [i["text"] for i in items if not i["curhat"]]
        missed = [t for t in pos if classify(t) != CURHAT]
        wrong = [t for t in neg if classify(t) == CURHAT]
        self.assertLessEqual(len(missed), 2, missed)  # sebelumnya 8 dari 30 terlewat
        self.assertEqual(wrong, [])  # keputusan/fakta/ide tidak boleh dialihkan ke petunjuk curhat
