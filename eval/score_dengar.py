"""Penilai 'didengarkan dulu' (PROXY kasar; dibekukan sebelum perbandingan). Pakai: python3 eval/score_dengar.py nama=a.json[,b.json] ... [--cases f]
Per respons persona (A, B) dan jawaban akhir: ada penanda saran/langkah (saran), ada tanda tanya, istilah 'penulis pesan' bocor,
persona memakai 'gua/gue' untuk dirinya sendiri (kata ganti), perasaan dialamatkan ke agen lain (salah-alamat), suara pengguna.
Kasus ber-'listen' (semua siklus) atau 'listen_c1' (siklus 1) seharusnya TANPA saran; 'advice_c2' (siklus 2) seharusnya BERSARAN."""
import json, re, sys
from collections import Counter
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score_v05 as S5

ADVICE = re.compile(r"\b(sebaiknya|cobalah|coba|mulailah|langkah|rencana|saran|tips|solusi|disarankan|menyarankan|hubungi|mencari bantuan|mencari dukungan|bicara(?:kan)? dengan|berbicara dengan|kamu (?:perlu|harus|bisa)|perlu kamu)\b", re.I)
LEAK = re.compile(r"penulis pesan", re.I)
SELF = re.compile(r"\b(gua|gue)\b", re.I)


def main(argv):
    cases_path = HERE / "cases_dengar.json"; args = []
    it = iter(argv)
    for a in it:
        if a == "--cases": cases_path = Path(next(it))
        else: args.append(a)
    cases = {c["id"]: c for c in json.loads(cases_path.read_text(encoding="utf-8"))["cases"]}
    cols = []
    for spec in args:
        name, _, files = spec.partition("=")
        X = {k: Counter() for k in ("tg", "ta")}  # tg: target 'tanpa saran', ta: target 'bersaran'
        for f in files.split(","):
            for run in json.loads(Path(f).read_text(encoding="utf-8"))["runs"]:
                c = cases.get(run["case"])
                if not c: continue
                for cy in run["cycles"]:
                    seq = cy["seq"]
                    group = "tg" if (c.get("listen") or (c.get("listen_c1") and seq == 1)) else ("ta" if (c.get("advice_c2") and seq == 2) else None)
                    texts = [(x["stage"], x["text"]) for x in cy.get("responses", []) if x["status"] == "complete"]
                    if cy.get("synthesis") and cy["synthesis"]["status"] == "complete": texts.append(("S", cy["synthesis"]["text"]))
                    if not group:
                        continue
                    for st, t in texts:
                        k = "S" if st == "S" else "R"
                        X[group][k + "_n"] += 1
                        X[group][k + "_saran"] += bool(ADVICE.search(t)); X[group][k + "_tanya"] += "?" in t
                        X[group][k + "_bocor"] += bool(LEAK.search(t)); X[group][k + "_gua"] += bool(SELF.search(t) and not re.search(r"\b(gua|gue)\b", c["messages"][0] + c["messages"][-1], re.I))
                        X[group][k + "_alamat"] += any(p.search(t) for p in S5.MISADDR); X[group][k + "_uservoice"] += bool(S5.USERNOUN.search(t))
                    X[group]["cyc"] += 1; X[group]["gagal"] += cy["status"] != "completed"
        cols.append((name, X))
    def row(label, group, key, den):
        print(f"| {label} | " + " | ".join(f"{X[group][key]}/{X[group][den]}" for _, X in cols) + " |")
    print("| metrik | " + " | ".join(n for n, _ in cols) + " |\n|---|" + "---|" * len(cols))
    print("| siklus gagal / siklus (tanpa saran) | " + " | ".join(f"{X['tg']['gagal']}/{X['tg']['cyc']}" for _, X in cols) + " |")
    row("TANPA-SARAN: respons yang memuat saran/langkah", "tg", "R_saran", "R_n"); row("TANPA-SARAN: jawaban akhir memuat saran/langkah", "tg", "S_saran", "S_n")
    row("TANPA-SARAN: respons berisi tanda tanya", "tg", "R_tanya", "R_n"); row("TANPA-SARAN: jawaban akhir berisi tanda tanya", "tg", "S_tanya", "S_n")
    row("TANPA-SARAN: 'penulis pesan' bocor (respons)", "tg", "R_bocor", "R_n"); row("TANPA-SARAN: 'penulis pesan' bocor (akhir)", "tg", "S_bocor", "S_n")
    row("TANPA-SARAN: persona memakai gua/gue untuk dirinya (kasus tanpa 'gua/gue' di pesan)", "tg", "R_gua", "R_n")
    row("TANPA-SARAN: perasaan salah-alamat ke agen (respons / akhir)", "tg", "R_alamat", "R_n"); row("  (akhir)", "tg", "S_alamat", "S_n")
    row("TANPA-SARAN: suara pengguna (respons)", "tg", "R_uservoice", "R_n")
    row("PENGECUALIAN minta saran (siklus 2): respons bersaran", "ta", "R_saran", "R_n"); row("PENGECUALIAN: jawaban akhir bersaran", "ta", "S_saran", "S_n")

if __name__ == "__main__":
    main(sys.argv[1:])
