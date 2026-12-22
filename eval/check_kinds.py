"""Presisi/recall klasifikasi curhat (deterministik, tanpa model) pada eval/kinds_labeled.json."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from magi.kinds import CURHAT, classify

items = json.loads((Path(__file__).parent / "kinds_labeled.json").read_text(encoding="utf-8"))["items"]
tp = sum(1 for i in items if i["curhat"] and classify(i["text"]) == CURHAT)
fn = [i["text"] for i in items if i["curhat"] and classify(i["text"]) != CURHAT]
fp = [i["text"] for i in items if not i["curhat"] and classify(i["text"]) == CURHAT]
pos = sum(i["curhat"] for i in items)
print(f"recall curhat {tp}/{pos}; salah-curhat (false positive) {len(fp)}/{len(items) - pos}")
if "-v" in sys.argv:
    print("TERLEWAT:", *fn, sep="\n  "); print("SALAH POSITIF:", *fp, sep="\n  ")
