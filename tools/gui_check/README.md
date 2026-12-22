# Verifikasi browser GUI (opsional, hanya data tiruan)

Mengulang pemeriksaan tampilan dan perilaku GUI di Chrome headless. Butuh `google-chrome` dan `node` (>= 22, `WebSocket` bawaan).
Tidak menyentuh database pengguna: semua memakai berkas sementara dan server Ollama **tiruan** (jawaban buatan, bukan keluaran model).

Tiga skrip:

- `check_gui.js`: 77 pemeriksaan tata letak, streaming, scroll, keyboard, kontras, mobile, zoom (diwarisi dari v0.3, disesuaikan).
- `check_v04.js`: 47 pemeriksaan fitur v0.4: Jawaban MAGI, Lihat diskusi (tidak menutup sendiri), Salin (klik asli), sesi lama 6/6, tahap C gagal/terpotong (`[SYNERR]`, `[SYNTRUNC]`), tidak ada jawaban ganda setelah reload, panel Ingatan (filter, tambah, edit, nonaktifkan, hapus dengan konfirmasi, konflik), simpan dari pesan/respons, mobile.

- `screenshots.js`: membuat tangkapan layar dokumentasi dari GUI + Ollama tiruan pada database KOSONG (pesan fiktif): `node screenshots.js "$URL" <outdir>`.
- `check_real.js`: 9 pemeriksaan dengan **model asli** (Ollama sungguhan, database dan konfigurasi sementara, pesan uji fiktif): siklus 7/7, jawaban tampil, reload tanpa duplikasi, simpan dan hapus ingatan. Pakai: jalankan `magi --no-browser --port 18791 --db $D/real.db --config $D/cfg.json --model <model>` lalu `node tools/gui_check/check_real.js "$URL" $D/shots`.

```bash
D=$(mktemp -d); cd ~/magi
(FAKE_DELAY=0.0005 python3 tools/gui_check/fake_ollama.py 11981 &)           # server tiruan cepat untuk mengisi data
python3 tools/gui_check/seed_mock_db.py $D/mock.db http://127.0.0.1:11981    # 15 sesi: selesai, terpotong, gagal, dihentikan, terinterupsi, sesi lama 6 panggilan, tahap C gagal; 2 ingatan fiktif
# hentikan fake_ollama (pkill -f cocok dengan perintahnya sendiri di beberapa shell; matikan lewat PID bila perlu)
(python3 tools/gui_check/fake_ollama.py 11991 &)                              # server tiruan normal (tag [SLOW] [TRUNC] [ERR] [SYNERR] [SYNTRUNC] di pesan terbaru)
cp $D/mock.db $D/run.db
(MAGI_STATE_DIR=$D/state PYTHONPATH=src python3 -m magi --no-browser --port 18780 --db $D/run.db --config $D/cfg.json --endpoint http://127.0.0.1:11991 > $D/gui.log &)
URL=$(grep -o "http://127.0.0.1:[0-9]*/?t=[A-Za-z0-9_-]*" $D/gui.log | head -1)
mkdir -p $D/shots && node tools/gui_check/check_v04.js "$URL" $D/shots 11991     # hasil_v04.json + PNG
```

Untuk `check_gui.js`: salin ulang `mock.db` ke `run.db`, mulai ulang GUI, lalu `node tools/gui_check/check_gui.js "$URL" $D/shots 11991`. Tiap skrip butuh database segar (keduanya menambah sesi).
Pemeriksaan H5 mengharapkan path `run.db` dan `cfg.json` seperti di atas. `MAGI_STATE_DIR` mencegah catatan instans ditulis ke direktori rumah. Hentikan proses sisa (`magi`, `fake_ollama.py`, Chrome) setelah selesai.
