"""Memutar ulang HANYA tahap C dari diskusi yang sudah tersimpan (respons A dan B yang sama), dengan varian prompt sintesis.

Tujuan: membandingkan prompt sintesis dengan masukan identik, tanpa derau dari diskusi.  Varian = nama di VARIAN di bawah.
Pakai:  PYTHONPATH=src python3 eval/replay_synth.py --src eval/results/v05-baseline.json --variant kontrol --label rs-kontrol
Hanya siklus yang punya enam respons lengkap yang diputar; satu panggilan model per siklus. Keluaran berformat sama dengan run_eval.py
(bagian 'synthesis'), sehingga eval/score_v05.py dapat dipakai.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "eval"))

from magi import memory, prompts  # noqa: E402
from magi.ollama import DEFAULT_ENDPOINT, OllamaClient  # noqa: E402
from magi.personas import load_personas  # noqa: E402
from magi.store import Store  # noqa: E402
import synth_variants as V  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, required=True)
    ap.add_argument("--variant", default="kontrol", choices=sorted(V.VARIAN))
    ap.add_argument("--label", required=True)
    ap.add_argument("--cases", type=Path, default=ROOT / "eval" / "cases_v05.json")
    ap.add_argument("--only", help="id kasus dipisah koma")
    ap.add_argument("--model", default="qwen2.5:3b")
    ap.add_argument("--ctx", type=int, default=4096)
    ap.add_argument("--num-predict", type=int, default=220)
    a = ap.parse_args()
    cases = {c["id"]: c for c in json.loads(a.cases.read_text(encoding="utf-8"))["cases"]}
    src = json.loads(a.src.read_text(encoding="utf-8"))
    keep = set(a.only.split(",")) if a.only else None
    personas, client = load_personas(), OllamaClient(DEFAULT_ENDPOINT, read_timeout=180)
    names = [p.name for p in personas]
    var = V.VARIAN[a.variant]
    npred = min(a.num_predict * 3, a.ctx // 2)
    out_runs = []
    n = 0
    for run in src["runs"]:
        if keep and run["case"] not in keep:
            continue
        case = cases[run["case"]]
        store = Store(":memory:")  # hanya untuk memuat ingatan awal dan membangun konteks yang sama dengan aplikasi
        sid = store.create_session()
        for m in case.get("memory", []):
            store.add_memory(m["kind"], m["owner"], m["scope"], sid if m["scope"] == "session" else None, m["content"], "user")
        past_msgs, cycles = [], []
        for cy in run["cycles"]:
            new = {k: v for k, v in cy.items() if k != "synthesis"}
            by = {(x["agent"], x["stage"]): x["text"] for x in cy.get("responses", []) if x["status"] == "complete"}
            if all((nm, st) in by for nm in names for st in "AB") and "synthesis" in cy:
                A = {nm: by[(nm, "A")] for nm in names}
                B = {nm: by[(nm, "B")] for nm in names}
                prev = [type("C", (), {"user_message": u})() for u in past_msgs]
                mems = memory.select(store.memory_candidates(None, sid), cy["user"], memory.MEM_TOKENS - 40)
                ctxs = prompts.render_user_context(prev, 400)
                system, user = var(ctxs, memory.render(mems), cy["user"], prompts.render_stage(personas, A, "A"), prompts.render_stage(personas, B, "B"), personas, A, B)
                t0, parts, reason = time.perf_counter(), [], None
                gen = client.chat_stream(a.model, [{"role": "system", "content": system}, {"role": "user", "content": user}], num_ctx=a.ctx, num_predict=npred)
                while True:
                    try:
                        parts.append(next(gen))
                    except StopIteration as e:
                        reason = e.value
                        break
                text = "".join(parts).strip()
                new["synthesis"] = {"status": "truncated" if reason == "length" else "complete", "text": text}
                n += 1
                print(f"[{a.label}] {run['case']} rep{run['rep']} c{cy['seq']} {time.perf_counter() - t0:.1f}s", flush=True)
            past_msgs.append(cy["user"])
            cycles.append(new)
        out_runs.append({"case": run["case"], "rep": run["rep"], "cycles": cycles})
        store.close()
    res = {"label": a.label, "model": a.model, "variant": a.variant, "source": a.src.name, "settings": {"num_ctx": a.ctx, "num_predict": a.num_predict, "synth_predict": npred}, "n_synth": n, "runs": out_runs}
    (ROOT / "eval" / "results" / f"{a.label}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("disimpan", a.label, n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
