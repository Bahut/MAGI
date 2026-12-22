import unittest
from decimal import Decimal

from magi import calc
from magi.calc import CalcError, Quantity, evaluate, explicit_expressions, find_equations, format_quantity, parse_number


def v(expr):
    return evaluate(expr).value


class ParseTests(unittest.TestCase):
    def test_rupiah_and_thousands(self):
        self.assertEqual(parse_number("Rp3.000.000"), Quantity(Decimal(3000000), "Rp"))
        self.assertEqual(parse_number("Rp 1.250.000"), Quantity(Decimal(1250000), "Rp"))
        self.assertEqual(parse_number("3.000.000"), Quantity(Decimal(3000000), None))
        self.assertEqual(parse_number("800"), Quantity(Decimal(800), None))

    def test_decimal_comma_and_multipliers(self):
        self.assertEqual(parse_number("2,5 juta"), Quantity(Decimal(2500000), "Rp"))
        self.assertEqual(parse_number("1,5jt"), Quantity(Decimal(1500000), "Rp"))
        self.assertEqual(parse_number("800 ribu"), Quantity(Decimal(800000), "Rp"))
        self.assertEqual(parse_number("12,5").value, Decimal("12.5"))
        self.assertEqual(parse_number("10 jam"), Quantity(Decimal(10), "jam"))

    def test_ambiguous_or_invalid_rejected_not_guessed(self):
        for bad in ("1.5", "12.50", "1.2.3", "1,2,3", "abc", "", "Rp", "3.00.000", "5 juta jam", "Rp5 jam"):
            with self.assertRaises(CalcError, msg=bad):
                parse_number(bad)


class EvalTests(unittest.TestCase):
    def test_basic_and_precedence(self):
        self.assertEqual(v("2 + 3 x 4"), 14)
        self.assertEqual(v("(2 + 3) x 4"), 20)
        self.assertEqual(v("10 / 4"), Decimal("2.5"))
        self.assertEqual(v("-5 + 2"), -3)
        self.assertEqual(v("7 − 2"), 5)
        self.assertEqual(v("1.250.000 dikurangi 480.000"), 770000)

    def test_money_scenarios(self):
        self.assertEqual(evaluate("Rp7.000.000 - Rp3.000.000"), Quantity(Decimal(4000000), "Rp"))
        self.assertEqual(v("3.000.000 - 1.200.000"), 1800000)
        self.assertEqual(v("3.000.000 - 1.000.000 - 1.200.000 - 300.000"), 500000)  # gaji - dana wajib
        self.assertEqual(v("6.000.000 - 800.000"), 5200000)
        self.assertEqual(v("2,5 juta x 2"), 5000000)
        self.assertEqual(evaluate("2,5 juta x 2").unit, "Rp")
        self.assertEqual(v("0,1 x 3"), Decimal("0.3"))  # Decimal: tanpa galat float

    def test_units(self):
        self.assertEqual(evaluate("10 jam x 4"), Quantity(Decimal(40), "jam"))
        self.assertEqual(evaluate("8 jam / 2 jam"), Quantity(Decimal(4), None))
        with self.assertRaises(CalcError):
            evaluate("Rp1.000 + 5 jam")
        with self.assertRaises(CalcError):
            evaluate("Rp1.000 x Rp2.000")

    def test_errors_and_hostile_input(self):
        for bad in ("", "1 +", "(1 + 2", "1 / 0", "__import__('os').system('x')", "1; 2", "2 ** 3", "abc + 1", "1 + 2)", "1.5 + 2", "a" * 500,
                    "1 + " * 80 + "1"):
            with self.assertRaises(CalcError, msg=bad[:30]):
                evaluate(bad)

    def test_format(self):
        self.assertEqual(format_quantity(Quantity(Decimal(4000000), "Rp")), "Rp4.000.000")
        self.assertEqual(format_quantity(Quantity(Decimal("2.5"), None)), "2,5")
        self.assertEqual(format_quantity(Quantity(Decimal(-130000), "Rp")), "-Rp130.000")
        self.assertEqual(format_quantity(Quantity(Decimal(40), "jam")), "40 jam")


class TextTests(unittest.TestCase):
    def test_equation_check_correct_and_wrong(self):
        ok, bad = find_equations("Jadi 7.000.000 - 3.000.000 = 4.000.000. Tapi 3.000.000 - 1.200.000 = 2.800.000 salah.")
        self.assertTrue(ok.ok)
        self.assertFalse(bad.ok)
        self.assertEqual(bad.computed.value, 1800000)
        self.assertEqual(bad.claimed.value, 2800000)

    def test_equation_with_words_and_units(self):
        eq = find_equations("Sisa uangmu Rp3.000.000 - Rp2.500.000 sama dengan Rp500.000 per bulan.")[0]
        self.assertTrue(eq.ok)
        self.assertFalse(find_equations("10 jam x 4 = 400 jam")[0].ok)
        self.assertTrue(find_equations("1.250.000 dikurangi 480.000 adalah 770.000")[0].ok)

    def test_rounding_to_claimed_precision(self):
        self.assertTrue(find_equations("10 / 3 = 3,33")[0].ok)
        self.assertFalse(find_equations("10 / 3 = 3,4")[0].ok)

    def test_no_false_equations_from_prose_or_ambiguity(self):
        for text in ("Tahun 2024 - 2025 adalah periode ajaran", "nomor 0812-3456 = rahasia", "Hasilnya 1.5 + 2 = 3.5", "kosnya Rp900.000 = mahal"):
            self.assertEqual(find_equations(text), [], text)

    def test_explicit_expressions_only_when_clear(self):
        ex = explicit_expressions("Berapa 1.250.000 dikurangi 480.000, cukup untuk kos Rp900.000?")
        self.assertEqual([(t, q.value) for t, q in ex], [("1.250.000 dikurangi 480.000", Decimal(770000))])
        self.assertEqual(explicit_expressions("Gajiku Rp3.000.000, kos 1.000.000 dan makan 1.200.000."), [])  # tanpa operator: tidak menebak
        self.assertEqual(explicit_expressions("jam 10-12 dan 3.000.000-1.000.000 tanpa spasi"), [])
        self.assertEqual(explicit_expressions("7.000.000 - 3.000.000 = 4.000.000"), [])  # sudah klaim: ditangani find_equations
        self.assertEqual(len(explicit_expressions("1 + 1 lalu 2 + 2 lalu 3 + 3", limit=2)), 2)


class WiringTests(unittest.TestCase):
    def run_cycle(self, text, **kw):
        from fakes import FakeClient
        from magi.discussion import Discussion
        from magi.personas import load_personas
        from magi.store import Store

        store = Store(":memory:")
        client = FakeClient()
        Discussion(store, client, load_personas(), "m", **kw).run_cycle(store.create_session(), text)
        return client

    def test_note_is_data_in_every_stage_only_when_enabled_and_explicit(self):
        text = "Berapa 1.250.000 dikurangi 480.000, apakah cukup untuk kos Rp900.000?"
        on = self.run_cycle(text, use_calc=True)
        for c in on.calls:  # tahap A, B, dan sintesis memuat hasil yang sama
            self.assertIn("- 1.250.000 dikurangi 480.000 = 770.000", c["user"])
            self.assertLess(c["user"].index("=== HASIL HITUNG"), c["user"].index("=== TUGAS"))
        self.assertNotIn("HASIL HITUNG", " ".join(c["user"] for c in self.run_cycle(text).calls))  # default mati
        self.assertNotIn("HASIL HITUNG", " ".join(c["user"] for c in self.run_cycle("Gajiku Rp3.000.000, kos 1.000.000, makan 1.200.000.", use_calc=True).calls))  # tanpa operator: tidak menebak
        self.assertEqual(calc.calc_note("kapan 12.5 + 3?"), "")  # angka ambigu ditolak, bukan ditebak


if __name__ == "__main__":
    unittest.main()


class HistoryNoteTests(unittest.TestCase):
    def test_previous_messages_labeled_and_limited(self):
        n = calc.calc_note("Ralat: 5 jam + 2 jam + 4 jam. Cukup?", ["Waktuku 12 jam. Tugas 5 jam + 4 jam + 4 jam. Cukup?"])
        self.assertIn("- 5 jam + 2 jam + 4 jam = 11 jam", n)
        self.assertIn("- (pesan sebelumnya) 5 jam + 4 jam + 4 jam = 13 jam", n)
        self.assertEqual(calc.calc_note("tanpa angka", ["juga tanpa"]), "")
        self.assertEqual(calc.calc_note("Gajiku 3.000.000, kos 1.000.000.", ["1.5 + 2"]), "")  # ambigu/tanpa operator: tidak menebak

    def test_history_flag_reaches_prompt_only_when_enabled(self):
        from fakes import FakeClient
        from magi.discussion import Discussion
        from magi.personas import load_personas
        from magi.store import Store

        for flag in (False, True):
            store, client = Store(":memory:"), FakeClient()
            d = Discussion(store, client, load_personas(), "m", use_calc=True, calc_history=flag)
            sid = store.create_session()
            d.run_cycle(sid, "Waktuku 12 jam. Tugas 5 jam + 4 jam + 4 jam. Cukup?")
            n0 = len(client.calls)
            d.run_cycle(sid, "Ralat: 5 jam + 2 jam + 4 jam. Cukup?")
            second = " ".join(c["user"] for c in client.calls[n0:])
            self.assertIn("5 jam + 2 jam + 4 jam = 11 jam", second)
            self.assertEqual("(pesan sebelumnya) 5 jam + 4 jam + 4 jam = 13 jam" in second, flag)
