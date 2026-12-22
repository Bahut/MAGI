"""Menjalankan dua varian kode secara BERSELANG-SELING per ulangan (urutan diacak dengan seed tercatat).

Pakai: python3 eval/ab_run.py --a SRC_A --b SRC_B --label-a base --label-b cand --reps 3 --seed 20261222
Hasil: eval/results/<label>.json (gabungan) + file per-ulangan <label>.rN.json
"""
import argparse
import os
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--a", required=True)
ap.add_argument("--b", required=True)
ap.add_argument("--label-a", required=True)
ap.add_argument("--label-b", required=True)
ap.add_argument("--reps", type=int, default=3)
ap.add_argument("--seed", type=int, required=True)
a = ap.parse_args()
rng = random.Random(a.seed)
order = []
for rep in range(a.reps):
    pair = [(a.label_a, a.a), (a.label_b, a.b)]
    rng.shuffle(pair)
    order.append([p[0] for p in pair])
    for label, src in pair:
        env = dict(os.environ, MAGI_SRC=str(Path(src).resolve()))
        subprocess.run([sys.executable, str(ROOT / "eval/run_eval.py"), "--label", f"{label}.r{rep + 1}", "--reps", "1", "--rep-offset", str(rep)], env=env, check=True)
print("urutan per ulangan:", order, "| seed", a.seed)
for label in (a.label_a, a.label_b):
    files = [str(ROOT / f"eval/results/{label}.r{r + 1}.json") for r in range(a.reps)]
    subprocess.run([sys.executable, str(ROOT / "eval/merge.py"), str(ROOT / f"eval/results/{label}.json"), *files], check=True)
