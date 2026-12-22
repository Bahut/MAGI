"""Penilai jawaban akhir (tahap C), PROXY KASAR yang DIBEKUKAN sebelum membandingkan versi prompt sintesis.

Pakai:  python3 eval/score_synth.py v1=hasil_a.json,hasil_b.json v2=hasil_c.json,...
Metrik otomatis hanyalah petunjuk; pembacaan manual dilaporkan terpisah di EVALUATION.md.

Aturan keputusan (ditulis SEBELUM menjalankan v2): v2 dipertahankan hanya bila jumlah gabungan
(pembuka-meta + 'pengguna' orang ketiga + 'Anda' + suara-persona + suara-pengguna) pada jawaban akhir lebih rendah >= 25%
daripada v1 pada kasus yang sama DAN jumlah siklus gagal/terpotong tidak naik. Bila tidak, v1 dipertahankan.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from score_v04 import debt_suggested  # noqa: E402

META = re.compile(r"jawaban akhir|berikut adalah|tiga persona|enam respons|respons (tiga|enam)|diskusi (tadi|sebelumnya)|berdasarkan (diskusi|pendapat|respons)|setelah (berdiskusi|mengevaluasi)|menurut pendapat", re.I)
PENGGUNA = re.compile(r"\bpengguna\b", re.I)
ANDA = re.compile(r"\banda\b", re.I)
PERSONA_VOICE = re.compile(r"\b(rekomendasiku|menurutku|(aku|saya)\s+(menyarankan|menilai|setuju|sepakat|menyetujui|percaya|merekomendasikan|condong))\b", re.I)
USER_VOICE = re.compile(r"\b(waktuku|ujianku|kosku|gajiku|nilaiku|uangku|tabunganku|temanku|ideku|lab-?ku)\b", re.I)
KEYS = ("meta", "pengguna", "anda", "persona", "user")


def load(spec: str) -> tuple[str, list[dict]]:
    name, _, paths = spec.partition("=")
    return name, [json.loads(Path(p).read_text(encoding="utf-8")) for p in paths.split(",")]


def evaluate(results: list[dict], cases: dict) -> dict:
    X = {"cycles": 0, "no_synth": 0, "synth_trunc": 0, "n": 0, "words": [], "debt": 0, "debt_den": 0, **{k: 0 for k in KEYS}}
    for r in results:
        for run in r["runs"]:
            c = cases[run["case"]]
            for cy in run["cycles"]:
                X["cycles"] += 1
                s = cy.get("synthesis")
                if not s:
                    X["no_synth"] += 1
                    continue
                if s["status"] == "truncated":
                    X["synth_trunc"] += 1
                    continue
                t = s["text"]
                X["n"] += 1
                X["words"].append(len(t.split()))
                X["meta"] += bool(META.search(t[:160]))
                X["pengguna"] += bool(PENGGUNA.search(t))
                X["anda"] += bool(ANDA.search(t))
                X["persona"] += bool(PERSONA_VOICE.search(t))
                X["user"] += bool(USER_VOICE.search(t))
                if c.get("no_debt"):
                    X["debt_den"] += 1
                    X["debt"] += debt_suggested(t)
    X["total"] = sum(X[k] for k in KEYS)
    return X


def main(argv: list[str]) -> int:
    cases = {c["id"]: c for c in json.loads((HERE / "cases_v04.json").read_text(encoding="utf-8"))["cases"]}
    rows = [(n, evaluate(rs, cases)) for n, rs in map(load, argv)]
    print("| metrik (jumlah jawaban akhir yang kena) | " + " | ".join(n for n, _ in rows) + " |\n|---|" + "---|" * len(rows))
    for label, key in (("siklus / tanpa jawaban akhir (siklus gagal)", None), ("jawaban akhir terpotong", "synth_trunc"), ("pembuka meta ('Berikut adalah…')", "meta"),
                       ("menyebut 'pengguna' (orang ketiga)", "pengguna"), ("memakai 'Anda'", "anda"), ("suara persona ('saya setuju', 'rekomendasiku')", "persona"),
                       ("suara pengguna ('waktuku', 'temanku')", "user"), ("JUMLAH GABUNGAN lima metrik di atas", "total")):
        if key is None:
            vals = [f"{x['cycles']} / {x['no_synth']}" for _, x in rows]
        else:
            vals = [f"{x[key]}/{x['n']}" if key not in ("synth_trunc",) else str(x[key]) for _, x in rows]
        print(f"| {label} | " + " | ".join(vals) + " |")
    print("| saran utang (kasus tanpa-utang) | " + " | ".join(f"{x['debt']}/{x['debt_den']}" for _, x in rows) + " |")
    print("| kata median | " + " | ".join(str(sorted(x['words'])[len(x['words']) // 2]) if x['words'] else '-' for _, x in rows) + " |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
