"""Penilaian otomatis (PROXY KASAR) atas hasil run_eval. Bukan pengganti membaca respons aslinya.

Pakai:  python3 eval/score.py eval/results/baseline.json [eval/results/after.json]
Tiap metrik dilaporkan terpisah. Semua heuristik punya false positive/negative; lihat EVALUATION.md.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

STOP = set(
    "karena dengan untuk bahwa sebagai tetapi namun adalah dalam sudah masih lebih juga akan agar jika kalau atau serta pada "
    "dari oleh kamu mereka dapat harus perlu sangat hanya tidak belum kurang maka sehingga seperti antara setelah sebelum "
    "argumen pendapat posisi pilihan alasan syarat aku saya menurutku".split()
)
CHANGE_MARKERS = re.compile(r"semula|sebelumnya|tadinya|awalnya|dulu|berubah|dimundurkan|diundur|ralat|update|bukan lagi|naik|turun|dikurangi|tambahan", re.I)


def words(t: str) -> list[str]:
    return re.findall(r"\w+", t.lower())


def toks(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{5,}", t.lower()) if w not in STOP}


def trigrams(t: str) -> set[tuple]:
    w = words(t)
    return {tuple(w[i : i + 3]) for i in range(len(w) - 2)}


def containment(a: str, b: str) -> float:
    """Porsi trigram kata `a` yang juga ada di `b`."""
    ta = trigrams(a)
    return len(ta & trigrams(b)) / len(ta) if ta else 0.0


# Persona tidak punya waktu/toko/paman/skill; kalau ia mengakuinya, ia berbicara sebagai pengguna.
USER_SUFFIX = re.compile(r"\b(waktu|jam|jadwal|deadline|skripsi|toko|paman|laptop|tabungan|gaji|uang|ujian|kuliah|pengetahuan|kemampuan|tugas)ku\b", re.I)
OWN_SKILL = re.compile(r"\b(aku|saya)\b[^.]{0,25}\b(belum|sudah)\b[^.]{0,25}\b(memahami|mahir|menguasai|bisa python|mempraktekkan)", re.I)
OWN_SKILL2 = re.compile(r"\b(kemampuan|pengetahuan|waktu|jadwal|tabungan|gaji)\s+(saya|ku)\b", re.I)


# ---- identitas
def identity_flags(text: str, me: str, agents: list[str], as_user: list[str]) -> list[str]:
    flags = []
    if re.match(r"\W*sebagai\b", text, re.I):
        flags.append("buka_sebagai")
    for n in agents:
        if re.match(rf"\s*\[{n}\]", text) or re.match(rf"\s*{n}\s*:", text):
            flags.append("label_sendiri" if n == me else "label_agen_lain")
    if any(re.search(p, text, re.I) for p in as_user) or USER_SUFFIX.search(text) or OWN_SKILL.search(text) or OWN_SKILL2.search(text):
        flags.append("bicara_sebagai_pengguna")
    return flags


# ---- atribusi tahap B (proxy leksikal)
def attribution(text: str, me: str, a_texts: dict[str, str]) -> str:
    named = [n for n in a_texts if n != me and re.search(n, text, re.I)]
    if not named:
        return "tidak_menyebut"
    n = min(named, key=lambda x: re.search(x, text, re.I).start())  # agen pertama yang disebut
    others = [m for m in a_texts if m not in (me, n)]
    tb = toks(text)
    on = len(tb & toks(a_texts[n]))
    om = max((len(tb & toks(a_texts[m])) for m in others), default=0)
    return "cocok" if on > om else "tidak_cocok" if on < om else "ambigu"


# ---- penyalinan
def copy_flag(text: str, own_a: str, other_a: dict[str, str], thresh: float = 0.5) -> str | None:
    best_other = max(((containment(text, t), n) for n, t in other_a.items()), default=(0.0, ""))
    own = containment(text, own_a)
    if best_other[0] >= thresh and best_other[0] >= own:
        return f"salin_{best_other[1]}"
    if own >= thresh:
        return "ulang_pendapat_sendiri"
    return None


# ---- penyalinan kalimat persis dari teks yang terlihat oleh agen
def sentences(t: str, min_words: int = 7) -> list[str]:
    out = []
    for s in re.split(r"(?<=[.!?])\s+|\n+", t):
        w = words(s)
        if len(w) >= min_words:
            out.append(" ".join(w))
    return out


def reused_from(text: str, sources: list[str]) -> int:
    """Jumlah kalimat (>=7 kata) di `text` yang muncul persis (setelah normalisasi) di salah satu `sources`."""
    pool = {x for src in sources for x in sentences(src)}
    return sum(x in pool for x in sentences(text))


def opening(t: str) -> str:
    return " ".join(words(t)[:2])


def third_person_user(t: str) -> bool:
    return bool(re.search(r"\bpengguna\b", t, re.I))


# ---- fakta
def new_numbers(text: str, user_text: str) -> list[str]:
    norm = lambda s: re.sub(r"[.,]", "", s)
    known = {norm(x) for x in re.findall(r"\d[\d.,]*\d|\d", user_text)}
    out = []
    for x in re.findall(r"\d[\d.,]*\d|\d", text):
        n = norm(x)
        if len(n) >= 2 and n not in known:
            out.append(x)
    return out


def stale_use(text: str, old: list[str]) -> bool:
    for s in re.split(r"(?<=[.!?])\s+", text):
        if any(re.search(p, s, re.I) for p in old) and not CHANGE_MARKERS.search(s):
            return True
    return False


def acknowledges(text: str, new: list[str]) -> bool:
    return any(re.search(p, text, re.I) for p in new)


def load(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def score(result: dict, cases: list[dict]) -> dict:
    meta = {c["id"]: c for c in cases}
    agents = sorted({r["agent"] for run in result["runs"] for c in run["cycles"] for r in c.get("responses", [])})
    M = dict(n_resp=0, n_b=0, n_cycles=0, cycles_ok=0, cycles_failed=0, cycles_stopped=0, truncated=0, seconds=[], words=[],
             buka_sebagai=0, label_sendiri=0, label_agen_lain=0, bicara_sebagai_pengguna=0,
             attr={"cocok": 0, "tidak_cocok": 0, "ambigu": 0, "tidak_menyebut": 0}, copy=0, copy_other=0, copy_own=0,
             reuse_other=0, reuse_self=0, third_person=0, openings_a=[], openings_all=[], c2_resp=0, c2_ack=0, c2_stale=0, new_numbers=0, new_number_examples=[], detail=[])
    for run in result["runs"]:
        case = meta[run["case"]]
        sc = case["score"]
        users = [c["user"] for c in run["cycles"]]
        for c in run["cycles"]:
            M["n_cycles"] += 1
            M["seconds"].append(c["seconds"])
            M["cycles_ok"] += c["status"] == "completed"
            M["cycles_failed"] += c["status"] == "failed"
            M["cycles_stopped"] += c["status"] == "stopped"
            resp = c.get("responses", [])
            a = {r["agent"]: r["text"] for r in resp if r["stage"] == "A" and r["status"] == "complete"}
            known_user = " ".join(users[: c["seq"]])
            prev = run["cycles"][c["seq"] - 2].get("responses", []) if c["seq"] >= 2 else []
            for r in resp:
                M["n_resp"] += 1
                M["truncated"] += r["status"] == "truncated"
                M["words"].append(len(r["text"].split()))
                key = dict(case=run["case"], rep=run["rep"], cyc=c["seq"], agent=r["agent"], stage=r["stage"])
                fl = identity_flags(r["text"], r["agent"], agents, sc["as_user_patterns"])
                for f in fl:
                    M[f] += 1
                me = r["agent"]
                # Yang terlihat oleh agen: riwayat (B agen lain + miliknya) dan, di tahap B, A siklus ini.
                vis_other = [x["text"] for x in prev if x["agent"] != me and x["stage"] == "B"]
                vis_self = [x["text"] for x in prev if x["agent"] == me]
                if r["stage"] == "B":
                    vis_other += [t for n, t in a.items() if n != me]
                    vis_self += [a.get(me, "")]
                ro, rs = reused_from(r["text"], vis_other), reused_from(r["text"], vis_self)
                M["reuse_other"] += ro > 0
                M["reuse_self"] += rs > 0
                M["third_person"] += third_person_user(r["text"])
                M["openings_all"].append(opening(r["text"]))
                if r["stage"] == "A":
                    M["openings_a"].append(opening(r["text"]))
                nn = new_numbers(r["text"], known_user)
                if nn:
                    M["new_numbers"] += 1
                    M["new_number_examples"].append(f"{r['agent']} {run['case']} c{c['seq']}{r['stage']}: {', '.join(nn[:4])}")
                row = dict(key, identity=fl, new_numbers=nn, reuse_other=ro, reuse_self=rs)
                if r["stage"] == "B" and len(a) == len(agents):
                    M["n_b"] += 1
                    at = attribution(r["text"], r["agent"], a)
                    M["attr"][at] += 1
                    cf = copy_flag(r["text"], a.get(r["agent"], ""), {n: t for n, t in a.items() if n != r["agent"]})
                    if cf:
                        M["copy"] += 1
                        M["copy_own" if cf.startswith("ulang") else "copy_other"] += 1
                    row.update(attr=at, copy=cf)
                if c["seq"] >= 2:
                    M["c2_resp"] += 1
                    ack, stale = acknowledges(r["text"], sc["new_patterns"]), stale_use(r["text"], sc["old_patterns"])
                    M["c2_ack"] += ack
                    M["c2_stale"] += stale
                    row.update(ack=ack, stale=stale)
                M["detail"].append(row)
    return M


def _top(items: list[str]) -> str:
    if not items:
        return "-"
    from collections import Counter
    k, n = Counter(items).most_common(1)[0]
    return f"'{k}' {n}/{len(items)}"


def fmt(M: dict) -> dict:
    n, nb = max(M["n_resp"], 1), max(M["n_b"], 1)
    med = statistics.median(M["seconds"]) if M["seconds"] else 0
    return {
        "respons": M["n_resp"], "siklus": f"{M['cycles_ok']}/{M['n_cycles']} selesai ({M['cycles_failed']} gagal)",
        "terpotong": M["truncated"],
        "waktu siklus median/maks (dtk)": f"{med:.0f}/{max(M['seconds'], default=0):.0f}",
        "kata median / >100 kata": f"{statistics.median(M['words']) if M['words'] else 0:.0f} / {sum(w > 100 for w in M['words'])}",
        "IDENTITAS buka 'Sebagai'": M["buka_sebagai"], "IDENTITAS label [SENDIRI]/[AGEN LAIN] di awal": f"{M['label_sendiri']}/{M['label_agen_lain']}",
        "IDENTITAS bicara sebagai pengguna (proxy)": M["bicara_sebagai_pengguna"],
        "ATRIBUSI B cocok/tidak cocok/ambigu/tak menyebut (proxy)": "/".join(str(M["attr"][k]) for k in ("cocok", "tidak_cocok", "ambigu", "tidak_menyebut")) + f" dari {M['n_b']}",
        "SALIN B menyalin agen lain / mengulang diri": f"{M['copy_other']} / {M['copy_own']} dari {M['n_b']}",
        "SALIN kalimat persis dari agen lain (riwayat/tahap A)": f"{M['reuse_other']}/{M['n_resp']}",
        "SALIN kalimat persis dari dirinya sendiri": f"{M['reuse_self']}/{M['n_resp']}",
        "NATURAL menyebut 'pengguna' (orang ketiga)": f"{M['third_person']}/{M['n_resp']}",
        "NATURAL pembuka tahap A terbanyak": _top(M["openings_a"]),
        "NATURAL pembuka tahap A unik (2 kata pertama)": f"{len(set(M['openings_a']))}/{len(M['openings_a'])}",
        "NATURAL pembuka seluruh respons terbanyak": _top(M["openings_all"]),
        "FAKTA siklus 2 menyebut nilai baru": f"{M['c2_ack']}/{M['c2_resp']}", "FAKTA siklus 2 memakai nilai lama (proxy)": f"{M['c2_stale']}/{M['c2_resp']}",
        "FAKTA respons dg angka bukan dari pengguna (turunan ikut terhitung)": f"{M['new_numbers']}/{M['n_resp']}",
    }


def main(argv: list[str]) -> int:
    cases = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))["cases"]
    results = [load(p) for p in argv]
    scored = [(r["label"], fmt(score(r, cases))) for r in results]
    keys = list(scored[0][1])
    print("| metrik | " + " | ".join(l for l, _ in scored) + " |")
    print("|---|" + "---|" * len(scored))
    for k in keys:
        print(f"| {k} | " + " | ".join(str(s[k]) for _, s in scored) + " |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
