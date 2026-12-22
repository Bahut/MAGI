"""Mengunci rasio kontras palet GUI (WCAG 2.x). Warna dibaca langsung dari app.css."""
import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / "src" / "magi" / "gui" / "static" / "app.css").read_text(encoding="utf-8")


def palette():
    root = re.search(r":root\s*\{(.*?)\}", CSS, re.S).group(1)
    return {k: v for k, v in re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})", root)}


def lum(hexcolor):
    h = hexcolor.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


P = palette()


class ContrastTests(unittest.TestCase):
    def test_palette_matches_spec(self):
        self.assertEqual(P["bg"].upper(), "#0B1010")
        self.assertEqual(P["surface"].upper(), "#141C1C")
        self.assertEqual(P["text"].upper(), "#E8EFEB")
        self.assertEqual(P["muted"].upper(), "#A8B8B2")
        self.assertEqual(P["amber"].upper(), "#F2B544")

    def test_normal_text_at_least_4_5(self):
        surfaces = ("bg", "surface", "surface2")
        for fg in ("text", "muted", "amber", "rei", "shinji", "asuka"):
            for bg in surfaces:
                self.assertGreaterEqual(ratio(P[fg], P[bg]), 4.5, f"{fg} di atas {bg}")
        self.assertGreaterEqual(ratio(P["error"], P["error-bg"]), 4.5)
        self.assertGreaterEqual(ratio(P["error"], P["surface"]), 4.5)
        self.assertGreaterEqual(ratio(P["on-amber"], P["amber"]), 4.5)  # teks tombol utama / chip tahap
        self.assertGreaterEqual(ratio(P["text"], P["error-bg"]), 4.5)

    def test_controls_and_indicators_at_least_3(self):
        for bg in ("bg", "surface", "surface2"):
            self.assertGreaterEqual(ratio(P["ctl"], P[bg]), 3.0, f"batas kontrol di atas {bg}")
            self.assertGreaterEqual(ratio(P["amber"], P[bg]), 3.0, f"fokus/indikator amber di atas {bg}")
        for a in ("rei", "shinji", "asuka", "error"):
            self.assertGreaterEqual(ratio(P[a], P["surface"]), 3.0, a)

    def test_error_is_distinguishable_from_asuka_by_more_than_color(self):
        # Warna error dan ASUKA memang berdekatan; pembedaan wajib lewat label/ikon dan komponen yang berbeda.
        app = (Path(__file__).resolve().parents[1] / "src" / "magi" / "gui" / "static" / "app.js").read_text(encoding="utf-8")
        for label in ("✕ GAGAL", "✕ Galat", "⚠ TERINTERUPSI"):
            self.assertIn(label, app)
        self.assertIn(".note.error", CSS)
        self.assertNotEqual(P["error"].upper(), P["asuka"].upper())
        self.assertNotIn("--asuka", re.search(r"\.note\.error[^}]*\}", CSS).group(0))

    def test_no_forbidden_decoration(self):
        for bad in ("text-shadow", "box-shadow", "filter:", "backdrop-filter", "@keyframes", "radial-gradient", "linear-gradient", "blur(", "animation:"):
            self.assertNotIn(bad, CSS.replace("animation: none", ""), bad)
        self.assertRegex(CSS, r"body\s*\{[^}]*background:\s*var\(--bg\)")  # latar solid
        self.assertIn("prefers-reduced-motion", CSS)
        for v in re.findall(r"letter-spacing:\s*(-?[\d.]+)em", CSS):
            self.assertLessEqual(float(v), 0.1, "tracking terlalu lebar")

    def test_body_text_size_and_line_height(self):
        self.assertRegex(CSS, r"\.reply-text\s*\{[^}]*font-size:\s*16px[^}]*line-height:\s*1\.6")
        self.assertRegex(CSS, r"--measure:\s*70ch")
        self.assertRegex(CSS, r"body\s*\{[^}]*font:\s*16px/1\.6")


if __name__ == "__main__":
    unittest.main()
