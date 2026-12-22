"""Mengisi database MOCK sementara lewat jalur kode nyata (Discussion + Store). Bukan percakapan pengguna."""
import sys, threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from magi.discussion import Discussion
from magi.ollama import OllamaClient
from magi.personas import load_personas
from magi.store import Store
db, endpoint = sys.argv[1], sys.argv[2]
st = Store(db); ps = load_personas(); cl = OllamaClient(endpoint, read_timeout=30)
def run(sid, text, cancel=None, synthesis=True):
    return Discussion(st, cl, ps, "fake:3b-q4", cancel=cancel, synthesis=synthesis).run_cycle(sid, text)
s1 = st.create_session()
for t in ["Aku bingung memilih antara dua proyek untuk semester ini. Waktuku hanya 10 jam per minggu dan aku belum pernah ikut lab. Mana yang sebaiknya jadi prioritas?",
          "Update: ternyata dosenku tidak mewajibkan salah satunya. Apakah itu mengubah pendapat kalian?",
          "Baik. Apa risiko terbesar dari pilihan yang kalian sarankan, dan bagaimana cara mengujinya dalam dua minggu pertama?"]:
    print("s1", run(s1, t).status)
s2 = st.create_session()
print("s2", run(s2, "Sesi dua: bagaimana membagi waktu kerja paruh waktu, kuliah, dan belajar bahasa Jepang?").status)
print("s2 trunc", run(s2, "[TRUNC] Lanjutan sesi dua dengan batas output yang terlalu kecil.").status)
s3 = st.create_session()
print("s3 err", run(s3, "[ERR] Sesi tiga: uji kegagalan di tengah siklus.").status)
s4 = st.create_session()
cid, seq = st.start_cycle(s4, "Sesi empat: siklus yang dihentikan pengguna.", "fake:3b-q4"); st.finish_cycle(cid, "stopped", "Dihentikan pengguna.")
for i in range(5, 13):
    s = st.create_session(); print("s%d" % i, run(s, f"Sesi {i}: pertanyaan singkat nomor {i} untuk memenuhi daftar sesi agar bisa digulir.").status)
s13 = st.create_session()  # sesi gaya v0.3: enam panggilan, tanpa jawaban akhir
print("s13 lama", run(s13, "Sesi tiga belas: dibuat tanpa jawaban akhir (seperti sesi dari versi lama).", synthesis=False).status)
# ingatan fiktif (bukan data pengguna)
st.add_memory("fact", "shared", "global", None, "Aku punya waktu 10 jam per minggu untuk proyek kuliah.", "user")
st.add_memory("note", "REI", "global", None, "Aku mau lihat asumsi biaya mundur sebelum menyetujui rencana apa pun.", "user")
s14 = st.create_session(); cid, _ = st.start_cycle(s14, "Sesi empat belas: siklus menggantung.", "fake:3b-q4")
st.close(); st = Store(db); print("terinterupsi saat dibuka:", st.interrupted_on_open)
s15 = st.create_session()  # dibuat terakhir agar nomor sesi lama tetap (14 = siklus menggantung)
print("s15 sintesis gagal", run(s15, "[SYNERR] Sesi lima belas: tahap C gagal setelah enam respons lengkap.").status)
st.close()
