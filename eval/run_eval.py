"""Menjalankan kasus evaluasi MAGI (satu sesi baru per kasus per ulangan) dan menyimpan respons ASLI.

Pakai:  PYTHONPATH=src python3 eval/run_eval.py --label baseline --reps 3
Hanya `messages` kasus yang dikirim ke agen; bagian `score` tidak pernah dipakai di sini.
Keluaran model disimpan apa adanya, termasuk respons terpotong dan siklus gagal.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = Path(os.environ.get("MAGI_SRC") or ROOT / "src").resolve()  # MAGI_SRC memilih salinan kode yang dievaluasi
sys.path.insert(0, str(SRC))

from magi.discussion import Discussion  # noqa: E402
from magi.ollama import DEFAULT_ENDPOINT, OllamaClient  # noqa: E402
from magi.personas import load_personas  # noqa: E402
from magi.store import Store  # noqa: E402


def load_cases(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def run_case(case: dict, rep: int, client, personas, model: str, num_ctx: int, num_predict: int,
             clock=time.perf_counter, payload_sink=None, extra: dict | None = None) -> dict:
    store = Store(":memory:")  # sesi baru: tanpa riwayat dari kasus lain
    # extra: opsi Discussion v0.4 (synthesis=, use_memory=). Kosong = perilaku bawaan kode yang dievaluasi.
    d = Discussion(store, client, personas, model, num_ctx=num_ctx, num_predict=num_predict, payload_sink=payload_sink, **(extra or {}))
    sid = store.create_session()
    other = None
    for m in case.get("memory", []):  # ingatan awal buatan pengguna (kasus ingatan); tidak dikirim bila use_memory mati
        target = sid
        if m["scope"] == "session" and m.get("sesi") == "lain":  # tersimpan di sesi lain (meniru kegagalan lingkup)
            other = other or store.create_session()
            target = other
        mid = store.add_memory(m["kind"], m["owner"], m["scope"], target if m["scope"] == "session" else None, m["content"], "user")
        if m.get("status") == "superseded":
            store.update_memory(mid, status="superseded")
    cycles = []
    for text in case["messages"]:  # hanya pesan pengguna
        t0 = clock()
        res = d.run_cycle(sid, text)
        cycles.append({"seq": res.seq, "status": res.status, "error": res.error, "seconds": round(clock() - t0, 2), "user": text})
    for c in store.get_cycles(sid):
        cycles[c.seq - 1]["responses"] = [
            {"agent": r.agent, "stage": r.stage, "position": r.position, "status": r.status, "text": r.content}
            for r in c.responses
        ]
        syn = getattr(c, "synthesis", None)
        if syn:
            cycles[c.seq - 1]["synthesis"] = {"status": syn.status, "text": syn.content}
    store.close()
    return {"case": case["id"], "rep": rep, "cycles": cycles}


def anon_path(p) -> str:
    """Jalur untuk dicatat di hasil: tanpa nama pengguna lokal (rumah -> ~; salinan sementara -> namanya saja)."""
    p = Path(p)
    try:
        return "~/" + str(p.relative_to(Path.home()))
    except ValueError:
        return "<salinan-sementara>/" + p.parent.name + "/" + p.name


def ollama_info(endpoint: str, model: str) -> dict:
    """Versi server dan digest model yang dipakai (dicatat agar run bisa dibandingkan)."""
    out = {}
    try:
        with urllib.request.urlopen(endpoint.rstrip("/") + "/api/version", timeout=5) as r:
            out["ollama_version"] = json.load(r).get("version")
        with urllib.request.urlopen(endpoint.rstrip("/") + "/api/tags", timeout=5) as r:
            out["model_digest"] = next((m["digest"][:12] for m in json.load(r)["models"] if m["name"] == model), None)
    except Exception as e:  # pencatatan saja; jangan menggagalkan run
        out["ollama_info_error"] = str(e)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--rep-offset", type=int, default=0, help="nomor ulangan dimulai dari offset+1")
    ap.add_argument("--model", default="qwen2.5:3b")
    ap.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    ap.add_argument("--ctx", type=int, default=4096)
    ap.add_argument("--num-predict", type=int, default=220)
    ap.add_argument("--synthesis", choices=["on", "off", "default"], default="off", help="tahap C (default off agar sebanding dengan baseline 6 panggilan)")
    ap.add_argument("--memory", choices=["on", "off", "default"], default="off")
    ap.add_argument("--calc", choices=["on", "off", "default"], default="default", help="catatan hasil hitung kalkulator (kandidat 2)")
    ap.add_argument("--memory-conflict", choices=["off", "annotate", "drop"], default="off")
    ap.add_argument("--calc-history", action="store_true", help="kalkulator juga memuat ekspresi dari dua pesan sebelumnya")
    ap.add_argument("--debug-payload", type=Path, help="DEBUG opt-in: tulis tiap payload request (JSONL, 0600) ke FILE; berisi isi percakapan uji")
    ap.add_argument("--only", help="id kasus dipisah koma (default: semua)")
    ap.add_argument("--cases", type=Path, default=ROOT / "eval" / "cases.json")
    ap.add_argument("--out", type=Path, default=ROOT / "eval" / "results")
    a = ap.parse_args(argv)

    cases, personas = load_cases(a.cases), load_personas()
    if a.only:
        keep = set(a.only.split(","))
        cases = [c for c in cases if c["id"] in keep]
    client = OllamaClient(a.endpoint, read_timeout=180)
    t0 = time.perf_counter()
    for _ in client.chat_stream(a.model, [{"role": "user", "content": "Halo"}], num_ctx=a.ctx, num_predict=8):
        pass  # pemanasan: memuat model agar waktu siklus tidak memuat waktu load
    warm = round(time.perf_counter() - t0, 2)

    extra = {}
    if a.synthesis != "default":
        extra["synthesis"] = a.synthesis == "on"
    if a.memory != "default":
        extra["use_memory"] = a.memory == "on"
    if a.memory_conflict != "off":
        extra["memory_conflict"] = a.memory_conflict
    if a.calc_history:
        extra["calc_history"] = True
    if a.calc != "default":
        extra["use_calc"] = a.calc == "on"
    runs = []
    for rep in range(a.rep_offset + 1, a.rep_offset + a.reps + 1):
        for case in cases:
            sink = None
            if a.debug_payload:
                def sink(pl, _c=case["id"], _r=rep):
                    fd = os.open(a.debug_payload, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                    with os.fdopen(fd, "a", encoding="utf-8") as f:
                        f.write(json.dumps({"case": _c, "rep": _r, **pl}, ensure_ascii=False) + "\n")
            r = run_case(case, rep, client, personas, a.model, a.ctx, a.num_predict, extra=extra, payload_sink=sink)
            runs.append(r)
            print(f"[{a.label}] {case['id']} rep{rep}: " + ", ".join(f"c{c['seq']} {c['status']} {c['seconds']}s" for c in r["cycles"]), flush=True)

    h = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()[:12]
    import magi as _magi
    pkg = Path(_magi.__file__).resolve().parent
    out = {
        "label": a.label, "model": a.model, "when": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "settings": {"num_ctx": a.ctx, "num_predict": a.num_predict, "temperature": "default Ollama (tidak diatur)", "reps": a.reps, "discussion_options": extra},
        "warmup_seconds": warm, "python": platform.python_version(), "src": anon_path(pkg), **ollama_info(a.endpoint, a.model),
        "code": {"prompts.py": h(pkg / "prompts.py"), "personas.toml": h(pkg / "personas.toml"), "discussion.py": h(pkg / "discussion.py")},
        "harness": {"score.py": h(ROOT / "eval/score.py"), "cases.json": h(a.cases)},
        "runs": runs,
    }
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / f"{a.label}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("disimpan:", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
