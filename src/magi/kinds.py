"""Perkiraan jenis pesan secara deterministik (tanpa panggilan model; tidak ditampilkan di UI).

Hasilnya hanya memilih petunjuk tugas yang cocok untuk agen (curhat tidak diperlakukan sebagai debat, dll.).
Ini perkiraan kasar berbasis kata kunci; bila ragu hasilnya "umum" (tanpa petunjuk khusus).
"""

from __future__ import annotations

import re

from . import calc

CURHAT, FAKTA, KEPUTUSAN, IDE, UMUM = "curhat", "fakta", "keputusan", "ide", "umum"

_EMOSI = re.compile(
    r"\b(sedih|kecewa|takut|cemas|khawatir|stres|stress|capek|lelah|minder|marah|kesal|galau|putus asa|frustrasi|frustasi|sakit hati|"
    r"malu|menyesal|kesepian|sendirian|menangis|nangis|tertekan|hancur|patah hati|gelisah|overthinking|down|bete|sedih banget|"
    r"iri|cemburu|menyerah|terpuruk|terbebani|kewalahan|kecil hati|rendah diri|tidak berguna|ragu pada diri\w*|"
    r"merasa (?:gagal|bersalah|sendiri|tidak mampu|tidak berharga)|sia-sia)\b", re.I)
_KEPUTUSAN = re.compile(
    r"(\batau\b|\bpilih\w*|\bsebaiknya\b|\bmending\b|\blebih baik\b|\bmana yang\b|\bharuskah\b|\bperlukah\b|\bbisa tidak\b|\bboleh tidak\b|"
    r"\blayak\b|\bterima tawaran\b|\blebih menguntungkan\b)", re.I)
_IDE = re.compile(r"\b(ide|proyek|aplikasi|bikin|membuat|rencana|usaha|startup|bisnis|fitur|riset|skripsi|prototipe)\b", re.I)
_TANYA = re.compile(r"^\s*(berapa|apa itu|apa yang dimaksud|siapa|kapan|di mana|dimana|mengapa|kenapa|bagaimana cara|apakah)\b|\b(berapa)\b", re.I)


# Permintaan EKSPLISIT untuk didengarkan dulu / tanpa saran. Sengaja sempit (frasa, bukan kata tunggal).
_DENGAR = re.compile(
    r"(?:pengin|ingin|mau|butuh|cuma|hanya|sekadar|minta)\s+(?:di)?(?:dengar|dengerin|dengarkan|denger|didengar)\w*"
    r"|(?:di)?(?:dengarkan|dengerin|didengar|didengerin)\s+(?:dulu|saja|aja|doang)"
    r"|(?:dengerin|dengarkan)\s+(?:gua|gue|aku|saya|dulu)"
    r"|jangan\s+(?:langsung\s+)?(?:di)?(?:kasih|kasi|beri|berikan|kasih)\w*\s+(?:\w+\s+){0,2}(?:rencana|solusi|saran|nasihat|nasehat|langkah|tips)"
    r"|(?:nggak|gak|ga|tidak|tak)\s+(?:butuh|perlu|usah|minta)\s+(?:\w+\s+)?(?:solusi|saran|nasihat|nasehat|rencana)"
    r"|curhat\s+(?:aja|saja|doang)", re.I)
_MINTA_SARAN = re.compile(r"\b(?:minta|tolong|kasih|beri|berikan)\w*\s+(?:\w+\s+){0,2}(?:saran|solusi|rencana|langkah|tips)\b|\bapa\s+(?:langkah|solusi|saran)\b|\bsekarang\s+(?:boleh|saatnya)\b", re.I)


def wants_listening(text: str) -> bool:
    """Pengguna secara eksplisit meminta didengarkan dulu atau tidak diberi rencana/saran (frasa tertentu, deterministik)."""
    return bool(_DENGAR.search(text))


def listening_mode(latest: str, previous: list[str]) -> bool:
    """Apakah tahap A, B, dan sintesis harus tanpa saran/langkah/rencana/pertanyaan.
    Ya bila pesan terbaru memintanya; atau pesan terbaru bernada curhat dan salah satu pesan sebelumnya di sesi ini memintanya,
    kecuali pesan terbaru sendiri meminta saran (permintaan terbaru menang)."""
    if wants_listening(latest):
        return True
    if _MINTA_SARAN.search(latest):
        return False
    return classify(latest) == CURHAT and any(wants_listening(m) for m in previous)


def classify(text: str) -> str:
    if wants_listening(text):  # permintaan eksplisit didengarkan = curhat, walau kata emosinya tidak dikenal
        return CURHAT
    emosi = len(set(m.group(0).lower() for m in _EMOSI.finditer(text)))
    keputusan = len(set(m.group(0).lower() for m in _KEPUTUSAN.finditer(text)))
    ide = len(set(m.group(0).lower() for m in _IDE.finditer(text)))
    fakta = (2 if _TANYA.search(text) else 0) + (2 if calc.explicit_expressions(text) else 0)
    scores = {CURHAT: emosi * 3, FAKTA: fakta, KEPUTUSAN: keputusan * 2, IDE: ide}
    best = max(scores.values())
    if best < 2:
        return UMUM
    for k in (CURHAT, FAKTA, KEPUTUSAN, IDE):  # urutan prioritas saat seri
        if scores[k] == best:
            return k
    return UMUM
