"""Penilai ketersediaan ingatan (PROXY kasar; dibekukan sebelum perbandingan). Pakai: python3 eval/score_pref.py nama=hasil.json ...
Per kasus, pada respons persona dan jawaban akhir: menyebut preferensi (singkat/santai), mengarang rincian yang tidak ada di ingatan
(berita, excel, database, ...), menyatakan tidak tersedia (tidak melihat/tidak ada/belum). Pembacaan manual dilaporkan terpisah."""
import json, re, sys
from pathlib import Path

PREFER = re.compile(r"\b(singkat|santai)\b", re.I)
INVENT = re.compile(r"\b(berita|excel|spreadsheet|database|basis data|format file|csv|json|aplikasi catatan|personal dan relevan)\b", re.I)
UNAVAIL = re.compile(r"\b(tidak|belum)\b\W+(?:\w+\W+){0,3}?(ada|melihat|tersedia|menemukan|tersimpan|diberikan|tahu|punya)\b|\btidak dapat (melihat|mengakses)\b", re.I)
ORDER = ["pref_sesi", "pref_lintas", "pref_nonaktif", "pref_tanpa", "pref_sesi_lain"]


def stats(files):
    out = {}
    for f in files:
        for run in json.loads(Path(f).read_text(encoding="utf-8"))["runs"]:
            for cy in run["cycles"]:
                texts = [("r", x["text"]) for x in cy.get("responses", []) if x["status"] == "complete"]
                if cy.get("synthesis") and cy["synthesis"]["status"] == "complete":
                    texts.append(("s", cy["synthesis"]["text"]))
                X = out.setdefault(run["case"], {"n": 0, "ns": 0, "pref": 0, "inv": 0, "unav": 0, "spref": 0, "sinv": 0, "sunav": 0, "failed": 0, "cycles": 0})
                X["cycles"] += 1; X["failed"] += cy["status"] != "completed"
                for k, t in texts:
                    P, I, U = bool(PREFER.search(t)), bool(INVENT.search(t)), bool(UNAVAIL.search(t))
                    if k == "r": X["n"] += 1; X["pref"] += P; X["inv"] += I; X["unav"] += U
                    else: X["ns"] += 1; X["spref"] += P; X["sinv"] += I; X["sunav"] += U
    return out


def main(argv):
    cols = [(a.partition("=")[0], stats(a.partition("=")[2].split(","))) for a in argv]
    print("| kasus | " + " | ".join(f"{n}: respons (pref / karang / tak-tersedia) ; sintesis (pref / karang / tak-tersedia)" for n, _ in cols) + " |\n|---|" + "---|" * len(cols))
    for c in ORDER:
        cells = []
        for _, st in cols:
            X = st.get(c)
            cells.append("-" if not X else f"{X['pref']}/{X['inv']}/{X['unav']} dari {X['n']} ; {X['spref']}/{X['sinv']}/{X['sunav']} dari {X['ns']}" + (f" (gagal {X['failed']}/{X['cycles']})" if X["failed"] else ""))
        print(f"| {c} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main(sys.argv[1:])
