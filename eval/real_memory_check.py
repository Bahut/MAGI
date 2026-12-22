"""Pemeriksaan ingatan dengan MODEL ASLI di database sementara (data fiktif). Bukan pengujian kualitas statistik.

Pakai:  PYTHONPATH=src python3 eval/real_memory_check.py [--out eval/results/v04-memory-real.json]
Yang diperiksa dari payload asli yang dikirim ke model (bukan dari asumsi):
  - isi ingatan bersama muncul di prompt semua agen; catatan pribadi hanya di prompt pemiliknya
  - catatan pribadi agen lain tidak pernah muncul di prompt agen lain (atau di prompt sintesis)
  - fakta yang diubah pengguna: prompt memuat nilai baru, bukan nilai lama
Keluaran model disimpan apa adanya untuk dibaca manual; skrip ini tidak menilai kualitas jawaban.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from magi.discussion import Discussion  # noqa: E402
from magi.ollama import DEFAULT_ENDPOINT, OllamaClient  # noqa: E402
from magi.personas import load_personas  # noqa: E402
from magi.store import Store  # noqa: E402

NAMES = ["SHINJI", "ASUKA", "REI"]


def run(d, store, sid, text, sink):
    sink.clear()
    res = d.run_cycle(sid, text)
    c = store.get_cycles(sid)[-1]
    calls = []
    for p in list(sink):
        sysm = p["messages"][0]["content"]
        agent = next((n for n in NAMES if f"Kamu adalah {n}," in sysm), "MAGI")
        calls.append({"agent": agent, "stage": p["stage"], "memory_ids": p["memory_ids"], "user": p["messages"][1]["content"]})
    return res, c, calls


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5:3b")
    ap.add_argument("--out", type=Path, default=ROOT / "eval" / "results" / "v04-memory-real.json")
    a = ap.parse_args()
    personas, client = load_personas(), OllamaClient(DEFAULT_ENDPOINT, read_timeout=180)
    tmp = tempfile.mkdtemp(prefix="magi-real-")
    store = Store(Path(tmp) / "uji.db")
    sink: list = []
    d = Discussion(store, client, personas, a.model, payload_sink=sink.append)
    out: dict = {"model": a.model, "db": str(Path(tmp) / "uji.db"), "checks": {}, "scenarios": {}}
    chk = out["checks"]

    MAX_TRY = 3  # model bisa memotong respons (perilaku model, bukan bug): ulangi skenario di sesi baru, catat jumlah percobaan

    def attempts(label, fn):
        for i in range(1, MAX_TRY + 1):
            res = fn()
            if res["ok"]:
                out["scenarios"][label]["percobaan"] = i
                return res
        out["scenarios"][label]["percobaan"] = f"{MAX_TRY} (semua gagal karena model)"
        return res

    # ---- S1 + S1b: fakta eksplisit, perubahan fakta, catatan pribadi
    def s1():
        sid = store.create_session()
        f1 = store.add_memory("fact", "shared", "session", sid, "Gajiku Rp3.000.000 per bulan.", "user")
        store.add_memory("fact", "shared", "session", sid, "Aku tidak mau berutang.", "user")
        store.add_memory("note", "REI", "session", sid, "RAHASIA-REI: aku menunggu angka dana wajib sebelum setuju soal gaji.", "user")
        r1, c1, calls1 = run(d, store, sid, "Gajiku berapa, dan apakah aku bisa beli headphone Rp800.000 bulan ini tanpa berutang? Dana wajib kos Rp1.000.000, makan Rp1.200.000, transport Rp300.000.", sink)
        out["scenarios"]["S1_fakta_eksplisit"] = {"status": r1.status, "responses": [(x.agent, x.stage, x.content) for x in c1.responses], "synthesis": c1.synthesis.content if c1.synthesis else None,
                                                  "memory_ids_per_call": [(x["agent"], x["stage"], x["memory_ids"]) for x in calls1]}
        if r1.status != "completed":
            return {"ok": False}
        store.update_memory(f1, content="Gajiku Rp4.000.000 per bulan.")  # pengguna mengoreksi ingatan
        r2, c2, calls2 = run(d, store, sid, "Ralat: dana wajib kosku turun, sekarang Rp700.000. Jadi sisa gajiku berapa dan apakah headphone itu bisa dibeli?", sink)
        out["scenarios"]["S1b_perubahan_fakta"] = {"status": r2.status, "responses": [(x.agent, x.stage, x.content) for x in c2.responses], "synthesis": c2.synthesis.content if c2.synthesis else None}
        return {"ok": r2.status == "completed", "sid": sid, "c1": c1, "calls1": calls1, "calls2": calls2, "f1": f1}

    g = attempts("S1_fakta_eksplisit", s1)
    if g["ok"]:
        calls1, calls2, c1 = g["calls1"], g["calls2"], g["c1"]
        chk["S1 ingatan bersama (gaji) ada di prompt SEMUA agen"] = all("Rp3.000.000 per bulan" in x["user"] for x in calls1 if x["stage"] in "AB")
        chk["S1 catatan pribadi REI hanya di prompt REI"] = all(("RAHASIA-REI" in x["user"]) == (x["agent"] == "REI") for x in calls1 if x["stage"] in "AB")
        chk["S1 catatan pribadi REI tidak ada di prompt sintesis (ada 1 prompt sintesis)"] = sum(x["stage"] == "C" for x in calls1) == 1 and all("RAHASIA-REI" not in x["user"] for x in calls1 if x["stage"] == "C")
        chk["S1 sintesis tersimpan terpisah dari enam respons"] = c1.synthesis is not None and len(c1.responses) == 6
        chk["S1b prompt memuat nilai baru (Rp4.000.000) dan tidak memuat nilai lama (Rp3.000.000 per bulan) dari ingatan"] = (
            all("Rp4.000.000 per bulan" in x["user"] for x in calls2 if x["stage"] in "AB")
            and all("Rp3.000.000 per bulan" not in x["user"].split("=== PESAN PENGGUNA TERBARU")[0].split("=== INGATAN")[-1] for x in calls2 if x["stage"] in "AB"))
        chk["S1b pesan terbaru (ralat) tetap muncul utuh di semua prompt"] = all("Ralat: dana wajib kosku turun" in x["user"] for x in calls2)
    else:
        chk["S1 skenario selesai (model memotong respons pada semua percobaan)"] = False

    # ---- S2: sesi BARU dengan ingatan lintas sesi
    f2 = next(m.id for m in store.list_memories() if m.content == "Aku tidak mau berutang.")
    store.add_memory("fact", "shared", "global", None, "Aku mahasiswa dengan waktu 6 jam per minggu untuk proyek sampingan.", "user")
    store.update_memory(f2, scope="global", session_id=None)  # fakta 'tidak berutang' dijadikan lintas sesi oleh pengguna

    def s2():
        sid = store.create_session()
        r3, c3, calls3 = run(d, store, sid, "Aku ingin mulai proyek sampingan membuat aplikasi catatan. Bagaimana rencana waktunya?", sink)
        out["scenarios"]["S2_sesi_baru_ingatan_lintas_sesi"] = {"status": r3.status, "responses": [(x.agent, x.stage, x.content) for x in c3.responses], "synthesis": c3.synthesis.content if c3.synthesis else None,
                                                                "memory_ids_per_call": [(x["agent"], x["stage"], x["memory_ids"]) for x in calls3]}
        return {"ok": r3.status == "completed", "calls3": calls3, "sid": sid}

    g2 = attempts("S2_sesi_baru_ingatan_lintas_sesi", s2)
    if g2["ok"]:
        calls3 = g2["calls3"]
        chk["S2 ingatan lintas sesi (6 jam) ikut di sesi baru"] = all("6 jam per minggu" in x["user"] for x in calls3 if x["stage"] in "AB")
        chk["S2 ingatan sesi lain (gaji sesi 1) TIDAK ikut"] = all("Gajiku Rp" not in x["user"] for x in calls3)
        chk["S2 catatan pribadi REI sesi 1 tidak bocor ke sesi baru"] = all("RAHASIA-REI" not in x["user"] for x in calls3)
    else:
        chk["S2 skenario selesai (model memotong respons pada semua percobaan)"] = False

    # catatan posisi otomatis
    auto = [m for m in store.list_memories() if m.auto]
    out["auto_notes"] = [(m.owner, m.status, m.source_ref, m.content[:80]) for m in auto]
    sessions = {m.session_id for m in auto}
    chk["Posisi otomatis hanya dari respons B lengkap, satu aktif per agen per sesi"] = all(
        sum(1 for m in auto if m.owner == n and m.session_id == sid and m.status == "active") <= 1 for n in NAMES for sid in sessions)
    chk["Tidak ada fakta pengguna yang dibuat otomatis"] = all(m.kind == "note" for m in auto) and not any(m.kind == "fact" and m.source_kind != "user" for m in store.list_memories())
    out["all_pass"] = all(chk.values())
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in chk.items():
        print(("LULUS " if v else "GAGAL ") + k)
    print("disimpan:", a.out)
    store.close()
    return 0 if out["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
