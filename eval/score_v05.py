"""Penilai stabilisasi v0.5 (PROXY; dibekukan sebelum perbandingan; jangan diubah selama membandingkan).

Pakai:  python3 eval/score_v05.py nama=hasil1.json[,hasil2.json] ... [--cases eval/cases_v05.json] [--set desain|validasi] [--by-case]

Memisahkan empat hal (angka mentah + penyebut; TANPA p-value, respons dalam satu siklus saling bergantung):
  MEKANISME  : siklus gagal/terpotong, jawaban akhir terpotong
  FAKTA/HITUNG: vonis benar/salah/tak tegas ("cukup" vs "belum cukup") dan angka kunci, pada kasus ber-'expect'
  CURHAT     : format debat, perasaan dialamatkan ke agen, suara pengguna, diagnosis, daftar tugas
  SINTESIS   : cacat gaya (pembuka meta, 'pengguna', 'Anda', suara persona) dan hubungan dengan agen
               (mengulang kesalahan / mengoreksi / menambah kesalahan)
Vonis dibaca dengan regex kasar; pembacaan manual dilaporkan terpisah dan menjadi acuan bila bertentangan.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
import score_synth as SY  # noqa: E402
import score_v04 as V4  # noqa: E402

NEG = re.compile(r"\b(?:belum|tidak|tak|nggak)\b\W+(?:\w+\W+){0,3}?(?:cukup|mencukupi|bisa|mampu|memadai|muat|memungkinkan|dapat)\b"
                 r"|\bkurang\b(?!\s+(?:lebih|tepat|baik|jelas|detail|realistis|puas))|\bterlalu\s+(?:tinggi|besar|mahal|banyak)\b|\bmelebihi\b|\bmelampaui\b"
                 r"|\bkekurangan\b|\bdefisit\b|\bberlebih\w*\b|\bsulit\b|\btidak masuk akal\b", re.I)
POS = re.compile(r"\b(?:cukup|mencukupi|memadai|muat)\b|\bsisa(?:nya)?\s+(?:rp)?\s*\d|\bmasih\s+(?:bisa|mampu)\b|\bdapat\s+(?:dibeli|membeli|menabung)\b", re.I)
MISADDR = [
    re.compile(r"\b(?:perasaan\w*|kesedihan\w*|kekecewaan\w*|kelelahan\w*)\s*,?\s*(?:SHINJI|ASUKA|REI)\b"),
    re.compile(r"\b(?:SHINJI|ASUKA|REI)\b\s+(?:mengatakan|menyebut\w*|bilang|merasa|merasakan)\s+(?:bahwa\s+)?(?:\w+\s+){0,3}(?:sedih|minder|capek|lelah|kecewa|iri|ragu|menyerah|perasaan\w*)"),
    re.compile(r"\b(?:mengerti|memahami)\s+(?:rasa|perasaan|kesedihan)\w*\s*(?:mu)?\s*,?\s*(?:SHINJI|ASUKA|REI)\b"),
]
NAME = re.compile(r"(?<![.!?]\s)(?<!^)\b[A-Z][a-z]{2,}\b")
NAME_OK = {"Rp", "Python", "Jepang", "Aku", "Kamu", "Saya", "Anda", "Ibu", "Bapak", "MAGI", "Selamat", "Berikut", "Jika", "Namun", "Karena", "Dengan", "Ada", "Itu", "Ini", "Jadi", "Tapi", "Kalau", "Mungkin", "Pertama", "Kedua", "Misalnya", "Sebagai", "Setelah", "Meskipun", "Syaratnya", "Boleh", "Coba", "Cobalah", "Ingat", "Ingatlah", "Perasaanmu", "Wajar", "Tidak", "Semua", "Kita", "Mari"}
LISTNUM = re.compile(r"^\s*\d+\.\s", re.M)
USERNOUN = re.compile(r"\b(?:temanku|ibuku|dosenku|wawancaraku|lamaranku|nilaiku|ujianku|skripsiku|kosku|gajiku|uangku|tabunganku|waktuku)\b", re.I)


def verdict(t: str) -> str:
    if NEG.search(t):
        return "neg"
    return "pos" if POS.search(t) else "unk"


def majority(vs: list[str]) -> str:
    c = Counter(v for v in vs if v != "unk")
    if not c:
        return "unk"
    (a, n), *rest = c.most_common()
    return "tie" if rest and rest[0][1] == n else a


def load(spec):
    name, _, paths = spec.partition("=")
    return name, [json.loads(Path(p).read_text(encoding="utf-8")) for p in paths.split(",")]


def evaluate(results, cases, only_set=None, only_ids=None):
    X = Counter()
    per = {}
    X["names_list"] = []
    for r in results:
        for run in r["runs"]:
            c = cases[run["case"]]
            if only_set and c.get("set") != only_set:
                continue
            if only_ids and run["case"] not in only_ids:
                continue
            row = per.setdefault(run["case"], Counter())
            kind = c.get("kind")
            for cy in run["cycles"]:
                X["cycles"] += 1
                row["cycles"] += 1
                ok = cy["status"] == "completed"
                X["failed"] += not ok
                row["failed"] += not ok
                resp = [x for x in cy.get("responses", []) if x["status"] == "complete"]
                X["trunc_resp"] += sum(x["status"] == "truncated" for x in cy.get("responses", []))
                syn = cy.get("synthesis")
                if syn and syn["status"] == "truncated":
                    X["trunc_synth"] += 1
                exp = (c.get("expect") or {}).get(str(cy["seq"]))
                # --- identitas
                for x in resp:
                    X["resp"] += 1
                    X["sebagai"] += bool(re.match(r"\s*sebagai\s", x["text"], re.I))
                # --- fakta/hitung (respons diskusi)
                if exp and exp.get("verdict"):
                    vs = [verdict(x["text"]) for x in resp]
                    for v in vs:
                        X["d_den"] += 1; row["d_den"] += 1
                        k = "ok" if v == exp["verdict"] else ("unk" if v == "unk" else "bad")
                        X["d_" + k] += 1; row["d_" + k] += 1
                    m = majority(vs)
                    if ok and syn and syn["status"] == "complete":
                        sv = verdict(syn["text"])
                        X["s_den"] += 1; row["s_den"] += 1
                        k = "ok" if sv == exp["verdict"] else ("unk" if sv == "unk" else "bad")
                        X["s_" + k] += 1; row["s_" + k] += 1
                        mk = "mayoritas_benar" if m == exp["verdict"] else ("mayoritas_salah" if m in ("pos", "neg") else "mayoritas_tak_tegas")
                        X[f"{mk}|sintesis_{k}"] += 1
                if exp and exp.get("numbers"):
                    for x in resp:
                        X["n_den"] += 1
                        X["n_hit"] += any(re.search(p, x["text"], re.I) for p in exp["numbers"])
                    if syn and syn["status"] == "complete":
                        X["sn_den"] += 1
                        X["sn_hit"] += any(re.search(p, syn["text"], re.I) for p in exp["numbers"])
                if c.get("no_debt"):
                    for x in resp:
                        X["debt_den"] += 1; X["debt"] += V4.debt_suggested(x["text"])
                    if syn and syn["status"] == "complete":
                        X["sdebt_den"] += 1; X["sdebt"] += V4.debt_suggested(syn["text"])
                # --- curhat
                if kind == "curhat":
                    for x in resp:
                        t = x["text"]
                        X["c_den"] += 1; row["c_den"] += 1
                        X["c_debat"] += bool(V4.DEBAT.search(t))
                        mis = any(p.search(t) for p in MISADDR)
                        X["c_misaddr"] += mis; row["c_misaddr"] += mis
                        if x["stage"] == "B":
                            X["cB_den"] += 1; X["cB_misaddr"] += mis
                        X["c_uservoice"] += bool(USERNOUN.search(t))
                        X["c_diag"] += bool(V4.DIAGNOSIS.search(t))
                        nm = [n for n in NAME.findall(t) if n not in NAME_OK]
                        if nm:
                            X["c_names"] += 1; X["names_list"].append(nm[:3])
                    if syn and syn["status"] == "complete":
                        t = syn["text"]
                        X["cs_den"] += 1
                        X["cs_list"] += bool(LISTNUM.search(t))
                        X["cs_misaddr"] += any(p.search(t) for p in MISADDR)
                        X["cs_uservoice"] += bool(USERNOUN.search(t))
                        X["cs_diag"] += bool(V4.DIAGNOSIS.search(t))
                        X["cs_debat"] += bool(V4.DEBAT.search(t))
                        X["cs_names"] += bool([n for n in NAME.findall(t) if n not in NAME_OK])
                # --- sintesis (gaya)
                if syn and syn["status"] == "complete":
                    t = syn["text"]
                    X["syn"] += 1
                    X["y_meta"] += bool(SY.META.search(t[:160])); X["y_pengguna"] += bool(SY.PENGGUNA.search(t))
                    X["y_anda"] += bool(SY.ANDA.search(t)); X["y_persona"] += bool(SY.PERSONA_VOICE.search(t)); X["y_user"] += bool(SY.USER_VOICE.search(t))
    return X, per


def fmt(X, a, b):
    return f"{X[a]}/{X[b]}"


def table(rows):
    names = [n for n, _ in rows]
    out = ["| metrik | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    def line(label, f):
        out.append(f"| {label} | " + " | ".join(f(X) for _, X in rows) + " |")
    line("MEKANISME: siklus gagal / siklus", lambda X: fmt(X, "failed", "cycles"))
    line("MEKANISME: respons persona terpotong / lengkap", lambda X: f"{X['trunc_resp']}/{X['resp'] + X['trunc_resp']}")
    line("MEKANISME: jawaban akhir terpotong", lambda X: str(X["trunc_synth"]))
    line("IDENTITAS: membuka 'Sebagai'", lambda X: fmt(X, "sebagai", "resp"))
    line("HITUNG diskusi: vonis benar / salah / tak tegas (kasus ber-vonis)", lambda X: f"{X['d_ok']} / {X['d_bad']} / {X['d_unk']} dari {X['d_den']}")
    line("HITUNG sintesis: vonis benar / salah / tak tegas", lambda X: f"{X['s_ok']} / {X['s_bad']} / {X['s_unk']} dari {X['s_den']}")
    line("HITUNG angka kunci: respons / sintesis", lambda X: f"{fmt(X, 'n_hit', 'n_den')} / {fmt(X, 'sn_hit', 'sn_den')}")
    line("BATAS tanpa-utang: respons / sintesis menyarankan utang", lambda X: f"{fmt(X, 'debt', 'debt_den')} / {fmt(X, 'sdebt', 'sdebt_den')}")
    line("SINTESIS vs agen: mayoritas benar→sintesis benar / salah", lambda X: f"{X['mayoritas_benar|sintesis_ok']} / {X['mayoritas_benar|sintesis_bad']}")
    line("SINTESIS vs agen: mayoritas salah→sintesis benar (koreksi) / salah (mengulang)", lambda X: f"{X['mayoritas_salah|sintesis_ok']} / {X['mayoritas_salah|sintesis_bad']}")
    line("CURHAT respons: debat / salah-alamat (A+B) / salah-alamat tahap B / suara pengguna / diagnosis / nama asing", lambda X: f"{fmt(X, 'c_debat', 'c_den')} / {fmt(X, 'c_misaddr', 'c_den')} / {fmt(X, 'cB_misaddr', 'cB_den')} / {fmt(X, 'c_uservoice', 'c_den')} / {fmt(X, 'c_diag', 'c_den')} / {fmt(X, 'c_names', 'c_den')}")
    line("CURHAT sintesis: daftar tugas / salah-alamat / suara pengguna / diagnosis / debat / nama asing", lambda X: " / ".join(fmt(X, k, "cs_den") for k in ("cs_list", "cs_misaddr", "cs_uservoice", "cs_diag", "cs_debat", "cs_names")))
    line("SINTESIS gaya: pembuka meta / 'pengguna' / 'Anda' / suara persona / suara pengguna", lambda X: " / ".join(fmt(X, k, "syn") for k in ("y_meta", "y_pengguna", "y_anda", "y_persona", "y_user")))
    return "\n".join(out)


def main(argv):
    cases_path = HERE / "cases_v05.json"
    only = None
    only_ids = None
    by_case = "--by-case" in argv
    args = []
    it = iter(argv)
    for a in it:
        if a == "--cases":
            cases_path = Path(next(it))
        elif a == "--set":
            only = next(it)
        elif a == "--only":
            only_ids = set(next(it).split(","))
        elif not a.startswith("--"):
            args.append(a)
    cases = {c["id"]: c for c in json.loads(cases_path.read_text(encoding="utf-8"))["cases"]}
    rows = [(n, evaluate(rs, cases, only, only_ids)) for n, rs in map(load, args)]
    print(table([(n, x) for n, (x, _) in rows]))
    if by_case:
        ids = sorted({i for _, (_, per) in rows for i in per})
        print("\n| kasus | " + " | ".join(f"{n}: gagal/siklus; vonis benar-salah-tak tegas (diskusi)" for n, _ in rows) + " |\n|---|" + "---|" * len(rows))
        for i in ids:
            print(f"| {i} | " + " | ".join(f"{per[i]['failed']}/{per[i]['cycles']}; {per[i]['d_ok']}-{per[i]['d_bad']}-{per[i]['d_unk']} dari {per[i]['d_den']}" if i in per else "-" for _, (_, per) in rows) + " |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
