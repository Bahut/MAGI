"""Alat hitung deterministik terbatas. Tidak memakai eval/exec dan tidak menjalankan kode dari model.

Cakupan sengaja kecil: + - x / dan tanda kurung pada angka (format Indonesia: "Rp3.000.000", "2,5 juta", "800 ribu").
Angka yang ambigu ditolak, bukan ditebak. Hasil hanya membantu memeriksa hitungan eksplisit; alat ini
tidak menentukan rekomendasi dan tidak membuktikan fakta lain (mis. apa arti sebuah angka dalam cerita).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

MULT = {"juta": Decimal(10) ** 6, "jt": Decimal(10) ** 6, "ribu": Decimal(10) ** 3, "rb": Decimal(10) ** 3, "miliar": Decimal(10) ** 9}
TIME_UNITS = {"jam", "menit", "hari", "minggu", "bulan", "tahun"}
OP_WORDS = {"ditambah": "+", "dikurangi": "-", "dikali": "*", "dibagi": "/"}
MAX_LEN = 200


class CalcError(ValueError):
    """Masukan tidak valid atau ambigu; pesan aman ditampilkan."""


@dataclass(frozen=True)
class Quantity:
    value: Decimal
    unit: str | None = None  # "Rp", salah satu satuan waktu, atau None


_NUM = re.compile(r"^(?P<rp>Rp\.?\s*)?(?P<n>\d+(?:[.,]\d+)*)\s*(?P<m>juta|jt|ribu|rb|miliar)?\s*(?P<u>jam|menit|hari|minggu|bulan|tahun)?$", re.I)


def parse_number(text: str) -> Quantity:
    """Mengurai satu angka berformat Indonesia. Titik hanya pemisah ribuan bila diikuti tepat 3 digit; koma = desimal.
    Bentuk seperti "1.5" (titik + bukan 3 digit) ambigu dan ditolak."""
    s = text.strip()
    m = _NUM.match(s)
    if not m:
        raise CalcError(f"Bukan angka yang dikenali: {text!r}")
    raw = m.group("n")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", raw):
        num = raw.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d+(,\d+)?", raw):
        num = raw.replace(",", ".")
    else:
        raise CalcError(f"Format angka ambigu: {raw!r} (pakai titik untuk ribuan dan koma untuk desimal)")
    try:
        v = Decimal(num)
    except InvalidOperation as e:  # pragma: no cover - dijaga regex
        raise CalcError(f"Angka tidak valid: {text!r}") from e
    mult = m.group("m")
    if mult:
        v *= MULT[mult.lower()]
    unit = "Rp" if (m.group("rp") or mult) else None
    if m.group("u"):
        if unit == "Rp":
            raise CalcError(f"Satuan campur (Rp dan waktu): {text!r}")
        unit = m.group("u").lower()
    return Quantity(v, unit)


_TOKEN = re.compile(
    r"\s*(?:(?P<num>(?:Rp\.?\s*)?\d+(?:[.,]\d+)*(?:\s*(?:juta|jt|ribu|rb|miliar))?(?:\s*(?:jam|menit|hari|minggu|bulan|tahun))?)"
    r"|(?P<op>[-+*/()x×÷−:])|(?P<word>ditambah|dikurangi|dikali|dibagi))",
    re.I,
)


def _tokens(expr: str) -> list:
    if len(expr) > MAX_LEN:
        raise CalcError("Ekspresi terlalu panjang.")
    out, i = [], 0
    while i < len(expr):
        if expr[i].isspace():
            i += 1
            continue
        m = _TOKEN.match(expr, i)
        if not m or m.end() == i:
            raise CalcError(f"Karakter tidak didukung di posisi {i}: {expr[i]!r}")
        if m.group("num") is not None:
            # "x" sesudah angka tanpa spasi bisa bagian kata; num sudah menelan satuan, jadi aman
            out.append(("num", parse_number(m.group("num"))))
        elif m.group("word"):
            out.append(("op", OP_WORDS[m.group("word").lower()]))
        else:
            o = m.group("op")
            out.append(("op", {"x": "*", "×": "*", "÷": "/", ":": "/", "−": "-"}.get(o, o)))
        i = m.end()
    return out


def _combine(op: str, a: Quantity, b: Quantity) -> Quantity:
    if op in "+-":
        if a.unit and b.unit and a.unit != b.unit:
            raise CalcError(f"Satuan tidak cocok: {a.unit} dan {b.unit}")
        unit = a.unit or b.unit  # satu sisi tanpa satuan mewarisi satuan sisi lain
        return Quantity(a.value + b.value if op == "+" else a.value - b.value, unit)
    if op == "*":
        if a.unit and b.unit:
            raise CalcError("Perkalian dua besaran bersatuan tidak didukung.")
        return Quantity(a.value * b.value, a.unit or b.unit)
    if b.value == 0:
        raise CalcError("Pembagian dengan nol.")
    if a.unit and b.unit:
        if a.unit != b.unit:
            raise CalcError(f"Satuan tidak cocok: {a.unit} dan {b.unit}")
        return Quantity(a.value / b.value, None)
    return Quantity(a.value / b.value, a.unit)


def evaluate(expr: str) -> Quantity:
    """Menghitung ekspresi aritmetika. Melempar CalcError bila ada yang tidak jelas."""
    toks = _tokens(expr)
    pos = 0

    def peek():
        return toks[pos] if pos < len(toks) else (None, None)

    def take():
        nonlocal pos
        pos += 1
        return toks[pos - 1]

    def atom() -> Quantity:
        t, v = peek()
        if t == "num":
            take()
            return v
        if (t, v) == ("op", "("):
            take()
            r = add()
            if peek() != ("op", ")"):
                raise CalcError("Kurung tidak seimbang.")
            take()
            return r
        if (t, v) == ("op", "-"):
            take()
            q = atom()
            return Quantity(-q.value, q.unit)
        raise CalcError("Ekspresi tidak lengkap.")

    def mul() -> Quantity:
        r = atom()
        while peek() in (("op", "*"), ("op", "/")):
            r = _combine(take()[1], r, atom())
        return r

    def add() -> Quantity:
        r = mul()
        while peek() in (("op", "+"), ("op", "-")):
            r = _combine(take()[1], r, mul())
        return r

    if not toks:
        raise CalcError("Ekspresi kosong.")
    r = add()
    if pos != len(toks):
        raise CalcError("Ada sisa ekspresi yang tidak dikenali.")
    return r


def format_quantity(q: Quantity) -> str:
    v = q.value
    neg = v < 0
    v = abs(v)
    if v == v.to_integral_value():
        ip, frac = f"{int(v):,}".replace(",", "."), ""
    else:
        s = f"{v.quantize(Decimal('0.01')):,.2f}"
        ip, frac = s.split(".")[0].replace(",", "."), "," + s.split(".")[1].rstrip("0")
        if frac == ",":
            frac = ""
    body = ip + frac
    if q.unit == "Rp":
        body = "Rp" + body
    elif q.unit:
        body += " " + q.unit
    return ("-" if neg else "") + body


# ---- ekspresi eksplisit di teks bebas ------------------------------------------------------------
_N = r"(?:Rp\.?\s?)?\d+(?:[.,]\d+)*(?:\s?(?:juta|jt|ribu|rb|miliar))?(?:\s(?:jam|menit|hari|minggu|bulan|tahun))?"
_OPSP = r"(?:\s[-+x×*/÷−:]\s|\s(?:ditambah|dikurangi|dikali|dibagi)\s)"
_EXPR = rf"{_N}(?:{_OPSP}{_N})+"
_CLAIM = re.compile(rf"(?P<e>{_EXPR})\s*(?:=|sama dengan|menjadi|jadi|hasilnya|adalah)\s*(?P<c>{_N})", re.I)
_EXPLICIT = re.compile(_EXPR, re.I)


@dataclass(frozen=True)
class Equation:
    text: str
    claimed: Quantity
    computed: Quantity
    ok: bool


def _same(claimed: Quantity, computed: Quantity) -> bool:
    if claimed.unit and computed.unit and claimed.unit != computed.unit:
        return False
    cv, kv = claimed.value, computed.value
    if cv == kv:
        return True
    dec = max(0, -cv.as_tuple().exponent)
    return round(kv, dec) == cv and dec < max(0, -kv.as_tuple().exponent)  # pembulatan ke presisi yang diklaim


def find_equations(text: str) -> list[Equation]:
    """Persamaan eksplisit "A - B = C" di teks (mis. respons agen). Yang tak bisa dihitung/ambigu dilewati, bukan ditebak."""
    out = []
    for m in _CLAIM.finditer(text):
        try:
            computed = evaluate(m.group("e"))
            claimed = parse_number(m.group("c"))
        except CalcError:
            continue
        out.append(Equation(m.group(0).strip(), claimed, computed, _same(claimed, computed)))
    return out


def explicit_expressions(text: str, limit: int = 5) -> list[tuple[str, Quantity]]:
    """Ekspresi aritmetika yang DITULIS eksplisit (operator dikelilingi spasi) tanpa tanda '='. Dilewati bila ambigu."""
    claimed_spans = [m.span("e") for m in _CLAIM.finditer(text)]
    out = []
    for m in _EXPLICIT.finditer(text):
        if any(a <= m.start() < b for a, b in claimed_spans):
            continue
        try:
            out.append((m.group(0).strip(), evaluate(m.group(0))))
        except CalcError:
            continue
        if len(out) >= limit:
            break
    return out


def calc_note(text: str, previous: tuple[str, ...] | list[str] = ()) -> str:
    """Blok data untuk prompt: hasil hitung ekspresi eksplisit di pesan pengguna (dan, bila diberikan, pesan sebelumnya,
    diberi label). Kosong bila tidak ada yang jelas. Hanya aritmetika mekanis; alat ini tidak menafsirkan arti angka
    dan tidak menentukan rekomendasi."""
    lines = [f"- {e} = {format_quantity(q)}" for e, q in explicit_expressions(text)]
    for prev in previous:
        lines += [f"- (pesan sebelumnya) {e} = {format_quantity(q)}" for e, q in explicit_expressions(prev, limit=3)]
    if not lines:
        return ""
    return ("=== HASIL HITUNG (dihitung alat aritmetika dari angka yang tertulis di pesan; hanya hitungan mekanis, "
            "arti dan relevansinya tetap kamu timbang sendiri) ===\n" + "\n".join(lines) + "\n\n")
