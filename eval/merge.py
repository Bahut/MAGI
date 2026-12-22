"""Menggabungkan file hasil per-ulangan (label.rN.json) menjadi satu file hasil. Menolak jika kode/pengaturan berbeda."""
import json
import sys
from pathlib import Path

out, files = sys.argv[1], sys.argv[2:]
rs = [json.loads(Path(f).read_text(encoding="utf-8")) for f in files]
key = lambda r: (json.dumps(r["code"], sort_keys=True), json.dumps({k: v for k, v in r["settings"].items() if k != "reps"}, sort_keys=True), r["model"], r.get("model_digest"), r.get("ollama_version"))
if len({key(r) for r in rs}) != 1:
    sys.exit("DITOLAK: kode atau pengaturan antar-file berbeda")
m = dict(rs[0])
m["label"] = Path(out).stem
m["runs"] = [run for r in rs for run in r["runs"]]
m["settings"] = {**rs[0]["settings"], "reps": len({run["rep"] for run in m["runs"]})}
m["when"] = [r["when"] for r in rs]
m["warmup_seconds"] = [r["warmup_seconds"] for r in rs]
Path(out).write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
print("gabungan:", out, "| ulangan:", sorted({run["rep"] for run in m["runs"]}), "| runs:", len(m["runs"]))
