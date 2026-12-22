"""Penilaian manual dengan label disamarkan.

  python3 eval/blind.py make A.json B.json --seed N --sheet SHEET.md --key KEY.json
  (nilai lembar SHEET.md tanpa membuka KEY.json; tulis LABELS.json)
  python3 eval/blind.py join LABELS.json KEY.json

Satu blok = satu siklus (semua respons tahap A dan B), diacak lintas varian dan kasus.
Kode penilaian per respons (dipisah spasi; '-' = tidak ada masalah):
  uv  agen berbicara sebagai pengguna / memakai kata ganti pengguna untuk dirinya ("pamanku", "waktuku", klaim kemampuan)
  n   KEGAGALAN PENALARAN ANGKA: fakta pengguna benar disebut, tetapi perhitungan/perbandingan yang dinyatakan salah
  f   fakta pengguna dilanggar atau diada-adakan (angka/kondisi/kemampuan yang tidak disebut diperlakukan sebagai fakta)
  c   (siklus 2) perubahan fakta diabaikan, nilai lama dipakai sebagai nilai sekarang, atau arah perubahan terbalik
  Hanya untuk tahap B:
  ab  atribusi benar   as  sebagian (pendirian benar, alasan/detail salah)   ax  salah (argumen/angka milik agen lain, atau dikarang)
  an  tidak menyebut agen lain / tidak bisa dinilai      cp  menyalin pendapat/kalimat agen lain tanpa alasan baru
"""
import json
import random
import sys
from collections import Counter
from math import comb
from pathlib import Path


def fisher(a, b, c, d):
    """p dua sisi uji eksak Fisher untuk tabel [[a,b],[c,d]]. Eksploratif; respons dalam satu siklus tidak independen."""
    r1, r2, c1, n = a + b, c + d, a + c, a + b + c + d
    pr = lambda x: comb(r1, x) * comb(r2, c1 - x) / comb(n, c1)
    p0 = pr(a)
    return min(1.0, sum(pr(x) for x in range(max(0, c1 - r2), min(r1, c1) + 1) if pr(x) <= p0 + 1e-12))


def blocks_of(result):
    for run in result["runs"]:
        users = [c["user"] for c in run["cycles"]]
        for c in run["cycles"]:
            yield dict(label=result["label"], case=run["case"], rep=run["rep"], cyc=c["seq"], users=users[: c["seq"]], responses=c.get("responses", []))


def make(files, seed, sheet, keyf):
    allb = [b for f in files for b in blocks_of(json.loads(Path(f).read_text(encoding="utf-8")))]
    random.Random(seed).shuffle(allb)
    key, lines = {}, ["# Lembar penilaian buta (label varian disembunyikan)\n", __doc__.split("Kode penilaian")[1].join(["Kode penilaian", ""]), "\n"]
    for i, b in enumerate(allb, 1):
        bid = f"K{i:02d}"
        key[bid] = {k: b[k] for k in ("label", "case", "rep", "cyc")} | {"n": len(b["responses"])}
        lines.append(f"\n## {bid} | kasus: {b['case']} | siklus {b['cyc']}\n")
        for j, u in enumerate(b["users"], 1):
            lines.append(f"Pengguna (pesan {j}): {u}\n")
        for j, r in enumerate(b["responses"], 1):
            tag = " [TERPOTONG]" if r["status"] == "truncated" else ""
            lines.append(f"{bid}.{j} [{r['stage']}] {r['agent']}{tag}: {r['text']}\n")
    Path(sheet).write_text("\n".join(lines), encoding="utf-8")
    Path(keyf).write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(f"blok: {len(allb)} | lembar: {sheet} | kunci (JANGAN dibuka sebelum menilai): {keyf}")


def join(labels_f, key_f, files):
    labels = json.loads(Path(labels_f).read_text(encoding="utf-8"))["labels"]
    key = json.loads(Path(key_f).read_text(encoding="utf-8"))
    results = {json.loads(Path(f).read_text(encoding="utf-8"))["label"]: json.loads(Path(f).read_text(encoding="utf-8")) for f in files}
    stat = {}
    for bid, info in key.items():
        codes = labels[bid]
        assert len(codes) == info["n"], (bid, len(codes), info["n"])
        run = next(r for r in results[info["label"]]["runs"] if r["case"] == info["case"] and r["rep"] == info["rep"])
        resp = run["cycles"][info["cyc"] - 1]["responses"]
        S = stat.setdefault(info["label"], Counter())
        for r, code in zip(resp, codes.split("|") if isinstance(codes, str) else codes):
            c = set(code.split())
            S["resp"] += 1
            S["uv"] += "uv" in c
            exp = info["case"] == "pengeluaran"
            S["resp_peng"] += exp
            if exp:
                for k in ("n", "f"):
                    S[k + "_peng"] += k in c
                S["fakta_any_peng"] += bool(c & {"n", "f", "c"})
            else:
                S["f_lain"] += "f" in c
                S["resp_lain"] += 1
            if info["cyc"] == 2:
                S["resp_c2"] += 1
                S["c_c2"] += "c" in c
            if r["stage"] == "B":
                S["B"] += 1
                for k in ("ab", "as", "ax", "an", "cp"):
                    S[k] += k in c
    return stat


def report(stat):
    labs = sorted(stat)
    keys = [("resp", "respons dinilai"), ("uv", "suara pengguna (uv)"), ("B", "respons tahap B"), ("ab", "atribusi benar"), ("as", "sebagian"),
            ("ax", "salah"), ("an", "tak menyebut/tak dinilai"), ("cp", "menyalin tanpa alasan baru"), ("resp_peng", "respons topik pengeluaran"),
            ("n_peng", "pengeluaran: kegagalan PENALARAN ANGKA (n)"), ("f_peng", "pengeluaran: fakta dilanggar/dikarang (f)"),
            ("fakta_any_peng", "pengeluaran: ada n/f/c"), ("f_lain", "topik lain: fakta dilanggar/dikarang (f)"), ("resp_c2", "respons siklus 2"),
            ("c_c2", "siklus 2: perubahan fakta salah (c)")]
    print("| metrik | " + " | ".join(labs) + " |\n|---|" + "---|" * len(labs))
    for k, name in keys:
        print(f"| {name} | " + " | ".join(str(stat[l][k]) for l in labs) + " |")
    if len(labs) == 2:
        a, b = labs
        print("\nUji eksak Fisher (eksploratif, respons tidak independen, tanpa koreksi perbandingan ganda):")
        for k, den, name in (("uv", "resp", "suara pengguna"), ("ab", "B", "atribusi benar"), ("cp", "B", "menyalin"), ("fakta_any_peng", "resp_peng", "fakta bermasalah (pengeluaran)")):
            print(f"  {name}: {a} {stat[a][k]}/{stat[a][den]} vs {b} {stat[b][k]}/{stat[b][den]}  p={fisher(stat[a][k], stat[a][den]-stat[a][k], stat[b][k], stat[b][den]-stat[b][k]):.2f}")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "make":
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("files", nargs=2)
        ap.add_argument("--seed", type=int, required=True)
        ap.add_argument("--sheet", required=True)
        ap.add_argument("--key", required=True)
        a = ap.parse_args(sys.argv[2:])
        make(a.files, a.seed, a.sheet, a.key)
    elif cmd == "join":
        report(join(sys.argv[2], sys.argv[3], sys.argv[4:]))
