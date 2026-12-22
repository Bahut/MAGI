"""Metrik sintesis TAMBAHAN yang ditulis SETELAH membaca baseline (pasca-baseline; diterapkan identik ke semua kondisi).

Menandai jawaban akhir yang: (a) menyapa penulis pesan dengan nama agen ('Kamu, SHINJI', 'perasaanmu, Asuka'),
(b) memakai vokatif 'Kamu,' di awal, (c) menciptakan hubungan ('putriku', 'anakku'), (d) memuat artefak '<SHINJI>'.
Pakai: python3 eval/score_v05b.py nama=hasil.json[,hasil2.json] ... [--cases ...]
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score_v05 as S  # noqa: E402

AG = r"(?:shinji|asuka|rei)"
NAMED = re.compile(rf"^\W*(?:kamu|anda)?\W*(?:wahai\s+)?{AG}\b|\b(?:kamu|anda)\s*,\s*{AG}\b|\b(?:mengerti|memahami|merasakan)\s+(?:\w+mu\s*,?\s*)?{AG}\b\s*[,.]|\bperasaan\w*\s*,?\s*{AG}\b", re.I)
VOC = re.compile(r"^\W*kamu\s*,", re.I)
REL = re.compile(r"\b(putriku|putraku|anakku|nak|sayangku|adikku|kakakku)\b", re.I)
ART = re.compile(r"<\s*(?:shinji|asuka|rei)\s*>", re.I)


def main(argv):
    only = None
    if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
        argv = [a for i, a in enumerate(argv) if a != "--only" and (i == 0 or argv[i - 1] != "--only")]
    cases = {c["id"]: c for c in json.loads((HERE / "cases_v05.json").read_text(encoding="utf-8"))["cases"]}
    rows = []
    for spec in argv:
        if spec.startswith("--"):
            continue
        name, files = S.load(spec)
        X = {"n": 0, "named": 0, "voc": 0, "rel": 0, "art": 0, "curn": 0, "curnamed": 0}
        for r in files:
            for run in r["runs"]:
                if only and run["case"] not in only:
                    continue
                for cy in run["cycles"]:
                    s = cy.get("synthesis")
                    if not s or s["status"] != "complete":
                        continue
                    t = s["text"]
                    X["n"] += 1
                    X["named"] += bool(NAMED.search(t)); X["voc"] += bool(VOC.search(t)); X["rel"] += bool(REL.search(t)); X["art"] += bool(ART.search(t))
                    if cases[run["case"]]["kind"] == "curhat":
                        X["curn"] += 1; X["curnamed"] += bool(NAMED.search(t) or REL.search(t))
        rows.append((name, X))
    print("| sintesis (jawaban akhir) | " + " | ".join(n for n, _ in rows) + " |\n|---|" + "---|" * len(rows))
    for lab, k, d in (("menyapa dengan nama agen", "named", "n"), ("vokatif 'Kamu,' di awal", "voc", "n"), ("hubungan karangan (putriku/anakku/...)", "rel", "n"), ("artefak <NAMA>", "art", "n"), ("CURHAT: nama agen atau hubungan karangan", "curnamed", "curn")):
        print(f"| {lab} | " + " | ".join(f"{X[k]}/{X[d]}" for _, X in rows) + " |")


if __name__ == "__main__":
    main(sys.argv[1:])
