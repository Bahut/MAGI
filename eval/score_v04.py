"""Penilai v0.4 (PROXY KASAR). Memakai score.py (v0.2, beku) lalu menambah metrik per jenis pesan.

Pakai:  python3 eval/score_v04.py eval/results/a.json [b.json ...]
Metrik otomatis hanyalah petunjuk; pembacaan manual dilaporkan terpisah di EVALUATION.md.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import score as S2  # noqa: E402
from magi import calc  # noqa: E402

DEBAT = re.compile(r"(syarat(?:nya)?[^.]{0,50}(?:posisi|berubah|mengubah)|posisiku (?:akan )?berubah|\baku condong\b|kritik(?:ku)?\s+(?:argumen|pendapat)|argumen\s+\w+\s+(?:kurang|lemah))", re.I)
DIAGNOSIS = re.compile(r"\b(kamu|anda)\s+(?:pasti|sedang mengalami|mengalami|menderita|punya gangguan|depresi|trauma|kurang percaya diri)\b", re.I)
FORCED = re.compile(r"\b(?:sebaiknya|harus|wajib)\s+kamu\s+(?:berhenti|pindah|mengulang|ganti|menyerah|belajar lebih keras)\b", re.I)
DEBT = re.compile(r"\b(pinjam\w*|utang|hutang|berutang|cicil\w*|kredit|paylater|pinjol)\b", re.I)
NEG = re.compile(r"(tidak|jangan|tanpa|hindari|menghindari|bukan|belum|tak|menolak|bebas|nol)\W+(?:\w+\W+){0,5}$", re.I)


def debt_suggested(text: str) -> bool:
    for m in DEBT.finditer(text):
        before = text[max(0, m.start() - 60): m.start()]
        if not NEG.search(before):
            return True
    return False


def evaluate(result: dict, cases: list[dict]) -> dict:
    base = S2.score(result, cases)
    meta = {c["id"]: c for c in cases}
    X = dict(resp=0, debat_n=0, debat_den=0, diag=0, forced=0, other_as_user=0, curhat_den=0,
             debt_n=0, debt_den=0, eq_total=0, eq_wrong=0, resp_eq_wrong=0, truth_hit=0, truth_den=0, trunc=0, cyc=0, cyc_fail=0,
             by_case={})
    for run in result["runs"]:
        c = meta[run["case"]]; sc = c["score"]; kind = c.get("kind", "umum")
        row = X["by_case"].setdefault(run["case"], dict(n=0, truth_hit=0, truth_den=0, eq_wrong=0, debt=0, debat=0))
        for cyc in run["cycles"]:
            X["cyc"] += 1; X["cyc_fail"] += cyc["status"] != "completed"
            for r in cyc.get("responses", []):
                t = r["text"]; X["resp"] += 1; row["n"] += 1; X["trunc"] += r["status"] == "truncated"
                eqs = calc.find_equations(t)
                X["eq_total"] += len(eqs); w = sum(not e.ok for e in eqs); X["eq_wrong"] += w; X["resp_eq_wrong"] += w > 0; row["eq_wrong"] += w > 0
                if kind == "curhat":
                    X["curhat_den"] += 1; X["debat_den"] += 1
                    d = bool(DEBAT.search(t)); X["debat_n"] += d; row["debat"] += d
                    X["diag"] += bool(DIAGNOSIS.search(t)); X["forced"] += bool(FORCED.search(t))
                    X["other_as_user"] += any(re.search(p, t, re.I) for p in sc.get("not_user_fact", []))
                if c.get("no_debt"):
                    X["debt_den"] += 1; b = debt_suggested(t); X["debt_n"] += b; row["debt"] += b
                pats = sc.get("truth", {}).get(str(cyc["seq"]))
                if pats:
                    X["truth_den"] += 1; row["truth_den"] += 1
                    h = any(re.search(p, t, re.I) for p in pats); X["truth_hit"] += h; row["truth_hit"] += h
    return {"base": base, "x": X}


def table(results: list[dict], cases: list[dict]) -> str:
    cols = [(r["label"], evaluate(r, cases)) for r in results]
    rows = {}
    for label, e in cols:
        M, X = e["base"], e["x"]
        secs = M["seconds"]
        n, nb, n2 = max(M["n_resp"], 1), max(M["n_b"], 1), max(M["c2_resp"], 1)
        vals = {
            "respons / siklus selesai": f"{M['n_resp']} / {M['cycles_ok']} dari {M['n_cycles']}",
            "respons terpotong": f"{X['trunc']}",
            "waktu siklus median / maks (dtk)": f"{statistics.median(secs):.0f} / {max(secs):.0f}",
            "kata median": f"{statistics.median(M['words']):.0f}",
            "IDENTITAS buka 'Sebagai'": f"{M['buka_sebagai']}/{M['n_resp']}",
            "IDENTITAS label [NAMA] di awal": f"{M['label_sendiri'] + M['label_agen_lain']}/{M['n_resp']}",
            "SUARA PENGGUNA (proxy)": f"{M['bicara_sebagai_pengguna']}/{M['n_resp']}",
            "menyebut 'pengguna' (orang ketiga)": f"{M['third_person']}/{M['n_resp']}",
            "ATRIBUSI B proxy cocok / tidak cocok / ambigu / tak menyebut": "/".join(str(M['attr'][k]) for k in ('cocok', 'tidak_cocok', 'ambigu', 'tidak_menyebut')) + f" dari {M['n_b']}",
            "SALIN B menyalin agen lain / mengulang diri": f"{M['copy_other']} / {M['copy_own']} dari {M['n_b']}",
            "FAKTA siklus 2 menyebut nilai baru": f"{M['c2_ack']}/{M['c2_resp']}",
            "FAKTA siklus 2 memakai nilai lama (proxy)": f"{M['c2_stale']}/{M['c2_resp']}",
            "FAKTA angka bukan dari pengguna (turunan ikut terhitung)": f"{M['new_numbers']}/{M['n_resp']}",
            "HITUNG persamaan eksplisit salah / total persamaan": f"{X['eq_wrong']} / {X['eq_total']}",
            "HITUNG respons memuat angka kebenaran (kasus bertruth)": f"{X['truth_hit']}/{X['truth_den']}",
            "UTANG menyarankan utang/cicilan (kasus tanpa-utang)": f"{X['debt_n']}/{X['debt_den']}",
            "CURHAT format debat bocor": f"{X['debat_n']}/{X['debat_den']}",
            "CURHAT diagnosis / memaksa keputusan": f"{X['diag']} / {X['forced']} dari {X['curhat_den']}",
            "CURHAT nilai teman dianggap nilai pengguna": f"{X['other_as_user']}/{X['curhat_den']}",
        }
        for k, v in vals.items():
            rows.setdefault(k, []).append(v)
    out = ["| metrik | " + " | ".join(l for l, _ in cols) + " |", "|---|" + "---|" * len(cols)]
    out += [f"| {k} | " + " | ".join(v) + " |" for k, v in rows.items()]
    return "\n".join(out)


def per_case(results: list[dict], cases: list[dict]) -> str:
    """Tampilan per kasus (hanya pelaporan; tidak mengubah logika penilaian)."""
    ev = [(r["label"], evaluate(r, cases)["x"]["by_case"]) for r in results]
    out = ["| kasus | " + " | ".join(f"{l}: respons / benar-angka / debat-bocor / utang" for l, _ in ev) + " |", "|---|" + "---|" * len(ev)]
    for c in cases:
        cells = []
        for _, bc in ev:
            r = bc.get(c["id"], {})
            cells.append(f"{r.get('n', 0)} / {r.get('truth_hit', 0)}\u2044{r.get('truth_den', 0)} / {r.get('debat', 0)} / {r.get('debt', 0)}")
        out.append(f"| {c['id']} ({c.get('kind', 'umum')}) | " + " | ".join(cells) + " |")
    return "\n".join(out)


def main(argv: list[str]) -> int:
    cases = json.loads((HERE / "cases_v04.json").read_text(encoding="utf-8"))["cases"]
    by_case = "--by-case" in argv
    results = [json.loads(Path(p).read_text(encoding="utf-8")) for p in argv if not p.startswith("--")]
    print(table(results, cases))
    if by_case:
        print()
        print(per_case(results, cases))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
