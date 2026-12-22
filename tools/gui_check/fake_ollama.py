import json, re, sys, time, threading, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
LOCK = threading.Lock(); COUNT = {"chat": 0}; SEEN = {}
POOL = {
 "REI": ["Pertanyaannya menganggap hanya ada dua jalan, padahal ada asumsi yang belum diperiksa: seberapa mudah keputusan ini dibatalkan kalau ternyata keliru.",
         "Dalam jangka panjang, pilihan yang tampak murah hari ini bisa menutup pilihan lain yang lebih berharga setahun lagi.",
         "Kita juga belum tahu informasi penting soal batas waktu dan siapa yang akan terdampak, jadi posisiku bergantung pada jawaban itu.",
         "Contoh karakter khusus yang harus tampil apa adanya: <b>tebal</b>, [SHINJI] dan & tanda kutip \"ganda\"."],
 "SHINJI": ["Aku ingin tahu dulu apa yang sebenarnya kamu inginkan, bukan hanya apa yang ingin kamu hindari, karena keputusan yang lahir dari rasa takut sulit bertahan.",
            "Kalau motivasinya datang dari tekanan orang lain, usahanya akan terasa berat dan mudah ditinggalkan saat lelah.",
            "Aku condong menunda sebentar dan memberi ruang untuk memikirkan apa yang membuatmu bersemangat di hari ketiga, bukan hanya hari pertama.",
            "Syaratnya, jika kamu bisa menyebut satu alasan yang benar-benar milikmu sendiri, posisiku akan berubah."],
 "ASUKA": ["Rencana ini belum realistis tanpa angka: berapa jam per minggu yang tersedia dan apa yang dikorbankan untuknya.",
           "Mulai dengan uji coba dua minggu, tetapkan hasil yang diukur sejak awal, dan siapkan rencana cadangan bila meleset.",
           "Biaya peluang juga harus dihitung; waktu yang hilang tidak bisa dikembalikan, jadi pilih yang bukti hasilnya paling jelas.",
           "Aku berubah pikiran kalau ada jadwal tertulis dan cadangan yang masuk akal."],
}
SYNTH = ["Dari keenam respons, yang paling kuat adalah mencoba dulu dalam skala kecil dua minggu sebelum memutuskan.",
         "Alasannya: biaya mundur masih rendah, dan hasilnya bisa diukur dengan angka yang kamu tetapkan sendiri di awal.",
         "Ada ketidaksepakatan nyata soal waktu: satu pendapat menekankan batas jam per minggu, yang lain menekankan motivasimu.",
         "Langkah pertama: tulis jadwal tertulis dan satu ukuran hasil, lalu tinjau ulang setelah dua minggu. Keputusan akhir tetap ada padamu."]


def text(agent, stage, n):
    if agent == "MAGI":
        return " ".join(SYNTH)
    p = POOL.get(agent, POOL["REI"]); k = (n % 3)
    sents = [p[(k + i) % 4] for i in range(4)] + (p[(k + 1) % 4:(k + 1) % 4 + 1])
    pre = "" if stage == "A" else "Menanggapi pendapat tadi: "
    return pre + " ".join(sents)
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def _j(self, o):
        b = json.dumps(o).encode(); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/_count": return self._j(COUNT)
        self._j({"models": [{"name": "fake:3b-q4", "digest": "x"}]})
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        sysm, user = req["messages"][0]["content"], req["messages"][1]["content"]
        agent = sysm.split(",")[0].replace("Kamu adalah ", "")
        synth = "Tulis jawaban akhir MAGI" in user
        if synth:
            agent = "MAGI"
        stage = "C" if synth else ("B" if "TAHAP B" in user else "A")
        with LOCK:
            latest = re.split(r"=== PESAN (?:PENGGUNA )?TERBARU ===", user)[-1].split("=== RESPONS TAHAP A")[0].split("=== PENDAPAT AWAL")[0]  # hanya pesan terbaru
            COUNT["chat"] += 1; key = latest[:60]; SEEN[key] = SEEN.get(key, 0) + 1; n = SEEN[key]
        slow = "[SLOW]" in latest; delay = 0.14 if slow else float(os.environ.get("FAKE_DELAY", "0.02"))
        self.send_response(200); self.send_header("Transfer-Encoding", "chunked"); self.end_headers()
        def chunk(o):
            d = (json.dumps(o) + "\n").encode(); self.wfile.write(b"%x\r\n" % len(d) + d + b"\r\n"); self.wfile.flush()
        try:
            words = text(agent, stage, n).split(" ")
            for i, w in enumerate(words):
                if "[SYNERR]" in latest and synth and i == 8:
                    chunk({"error": "model runner has unexpectedly stopped"}); self.wfile.write(b"0\r\n\r\n"); return
                if "[ERR]" in latest and n == 3 and i == 12:
                    chunk({"error": "model runner has unexpectedly stopped, this may be due to resource limitations or an internal error"}); self.wfile.write(b"0\r\n\r\n"); return
                chunk({"message": {"content": w + " "}, "done": False}); time.sleep(delay)
            reason = "length" if (("[TRUNC]" in latest and n == 2) or ("[SYNTRUNC]" in latest and synth)) else "stop"
            chunk({"message": {"content": ""}, "done": True, "done_reason": reason}); self.wfile.write(b"0\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError, OSError): pass
ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
