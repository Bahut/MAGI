# MAGI: catatan desain dan perilaku (Bahasa Indonesia)

Dokumen ini adalah README lengkap lama yang dipindahkan dari README.md (yang kini berbahasa Inggris dan ringkas). Isinya menjelaskan perilaku rinci: alur tujuh panggilan, ingatan, keamanan GUI, lokasi data. Status kualitas yang berlaku ada di [README.md](../README.md) dan [EVALUATION.md](../EVALUATION.md); bagian "Masalah yang diketahui" di bawah ini sudah disesuaikan dengan status terakhir.

> Versi 0.4.0a1, alfa eksperimental. Ketiga persona dijalankan oleh **satu model** secara bergiliran, bukan tiga pikiran independen. Jawaban akhir tidak menjamin kebenaran.

## Yang ada di v0.4.0a1

- **Jawaban MAGI**: setelah tiga pendapat awal dan tiga tanggapan, satu panggilan terpisah (bukan persona keempat) menyusun jawaban untukmu. Ada tombol *Salin jawaban*; keenam respons ada di *Lihat diskusi*.
- **Ingatan**: fakta yang kamu setujui dan catatan per agen, tersimpan di SQLite yang sama, dikelola penuh dari GUI (lihat, tambah, edit, nonaktifkan, hapus) atau perintah terminal.
- **Penyesuaian jenis pesan**: untuk pesan curhat, tugas agen tidak memaksa format debat ("posisi, alasan, syarat"), dan tahap B menegaskan bahwa perasaan milik penulis pesan. Deteksi memakai kata kunci (deterministik, tanpa panggilan model) dan **hanya mengenali sekitar 7 dari 10 curhat baru**; sisanya tetap mendapat format debat.
- **Kalkulator terbatas** (`src/magi/calc.py`): aritmetika eksplisit dengan format angka Indonesia; menolak input ambigu. Bisa diaktifkan lewat `Discussion(use_calc=True)` (opsional `calc_history=True`) dan **mati secara bawaan**: dievaluasi pada §16.4, angka kunci memang lebih sering muncul di jawaban, tetapi vonis "cukup/tidak cukup" tidak membaik (dan memburuk dengan riwayat). Alat hanya menghitung ekspresi yang tertulis jelas dan menolak sisanya.
- GUI dan CLI berbagi konfigurasi: `magi`, `magi gui`, `magi chat`, `magi install-launcher`.

## Persyaratan

- Python 3.11+ (tanpa dependensi pihak ketiga)
- Ollama terpasang dan aktif, dengan satu model terpasang. Dikembangkan dan diuji dengan `qwen2.5:3b` (Q4), cukup untuk GPU 6 GB.
- Browser modern untuk GUI. `node` (>= 22) dan `google-chrome` hanya untuk pemeriksaan browser opsional.

## Instalasi (Fedora)

```bash
sudo dnf install python3          # biasanya sudah ada
# Ollama: ikuti petunjuk resmi di https://ollama.com/download lalu jalankan layanannya
ollama pull qwen2.5:3b            # MAGI tidak pernah mengunduh model sendiri

git clone https://github.com/Bahut/MAGI.git magi && cd magi
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/magi install-launcher   # opsional: memasang perintah `magi` tanpa mengaktifkan venv
```

`magi install-launcher` menulis satu skrip kecil ke `~/.local/bin/magi` yang memanggil Python venv ini. Ia **tidak mengubah PATH** dan tidak menimpa berkas lain; bila `~/.local/bin` belum ada di PATH, ia mencetak barisnya untuk kamu tambahkan sendiri. Tanpa itu, jalankan `.venv/bin/magi` langsung atau `PYTHONPATH=src python3 -m magi`. Windows: lihat `bin/magi.cmd` dan `bin/magi.ps1` (belum diuji).

## Menjalankan

```bash
magi                 # GUI di browser (alamat dengan token dicetak di terminal)
magi gui             # sama
magi chat            # terminal
magi --info          # lokasi paket, persona, database, konfigurasi (tanpa Ollama)
magi --version
```

Opsi bersama: `--model`, `--endpoint`, `--ctx` (default 4096), `--num-predict` (default 220), `--read-timeout`, `--no-think`, `--db`, `--config`, `--personas`, `--debug-payload`. Khusus GUI: `--port` (default 8765), `--no-browser`, `--new-instance`.

**Prioritas pengaturan:** opsi CLI > berkas konfigurasi > bawaan, sama untuk GUI dan terminal. Berkas konfigurasi (JSON, tanpa percakapan) menyimpan model, endpoint, konteks, batas output, dan boleh memuat `"db": "/lokasi/magi.db"`. Perubahan di dialog Pengaturan GUI ikut disimpan; opsi CLI untuk satu proses tidak.

**Satu instans per database.** Menjalankan `magi` saat GUI untuk database yang sama sudah berjalan membuka instans itu, bukan server kedua. Identitasnya diperiksa dulu (token dan pid cocok; berkas basi atau program lain di port itu diabaikan). `magi chat` menolak berjalan pada database yang sedang dipakai GUI, karena dua proses saling menandai siklus `running` sebagai terinterupsi.

### Satu siklus: tujuh panggilan berurutan

1. **Tahap A, pendapat awal (3 panggilan):** tiap agen menjawab sendiri tanpa melihat yang lain.
2. **Tahap B, tanggapan (3 panggilan):** tiap agen membaca ketiga pendapat awal (isinya identik untuk semua) lalu mendukung, mengkritik, atau merevisi.
3. **Tahap C, Jawaban MAGI (1 panggilan):** permintaan baru **tanpa identitas persona**. Masukannya: pesan terbaru, fakta bersama yang relevan, pesan sebelumnya, dan keenam respons lengkap. Keluarannya disimpan terpisah, terkait siklus yang sama.

Tahap C hanya berjalan setelah keenam respons **lengkap**. Bila ada yang gagal, terpotong, atau dihentikan, tahap C tidak dimulai. Bila tahap C sendiri gagal atau terpotong, keenam respons tetap tersimpan, siklus ditandai `failed` (bukan sukses penuh), dan jawaban terpotong disimpan sebagai `truncated` untuk pemeriksaan, tidak ditampilkan sebagai jawaban lengkap. Sesi dari versi lama tetap enam panggilan tanpa jawaban akhir; MAGI tidak menyintesis ulang sendiri saat sesi dibuka. Satu siklus kira-kira 10 detik untuk enam panggilan dan 13 sampai 14 detik dengan tahap C (median; maks. ±19 detik) pada RTX 4050 dengan model 3B; lihat EVALUATION.md §15.9.

## GUI

- **Jawaban MAGI** adalah hasil utama tiap siklus; **Lihat diskusi** membuka keenam respons dan tidak menutup sendiri saat kamu membaca.
- **CENTRAL DOGMA** (bar atas): status, tahap, giliran ("Menyusun jawaban akhir" saat tahap C), progres 7 (atau 6 untuk sesi lama), tombol Berhenti, dan diagram tiga unit.
- **TERMINAL DOGMA** (kiri): tab **Sesi** dan **Ingatan**.
- Teks model ditampilkan apa adanya; autoscroll hanya bila kamu dekat dasar; streaming dibatasi laju; keyboard dan layar sempit didukung (lihat tangkapan layar di `docs/screenshots/`).

Perilaku: satu siklus aktif pada satu waktu; **Berhenti** memutus siklus (respons yang belum lengkap tidak disimpan); reload halaman menyambung kembali tanpa inference ganda; error dan terpotong ditampilkan apa adanya.

Keamanan: server hanya mengikat `127.0.0.1`/`::1`; token acak per proses ditukar menjadi cookie `HttpOnly; SameSite=Strict`; header `Host` dan `Origin` divalidasi; POST wajib header `X-Magi-Request`; ukuran permintaan dibatasi; teks dirender dengan `textContent`; CSP ketat; tanpa sumber eksternal, telemetri, atau cloud. Ini bukan isolasi antar-pengguna: siapa pun di komputer ini yang bisa membaca terminal atau daftar proses dapat melihat token.

## Ingatan

Ingatan memakai tabel `memories` di SQLite yang sama (tanpa database kedua, tanpa vector DB, tanpa embedding, tanpa panggilan model tambahan).

| | |
|---|---|
| **Jenis** | `fact` (fakta yang kamu setujui, dari pernyataanmu sendiri) atau `note` (catatan) |
| **Pemilik** | `Bersama` (dibaca ketiga agen) atau satu agen (hanya dibaca agen itu; kamu tetap melihat semuanya) |
| **Lingkup** | sesi ini saja, atau semua sesi |
| **Status** | aktif atau nonaktif (digantikan). Ada sumber, waktu dibuat, dan waktu diperbarui |

**Menyimpan hanya atas permintaanmu**: tombol *Simpan ke ingatan* pada pesanmu (atau teks yang kamu blok), *Ingat* pada respons, *Simpan ke ingatan* pada Jawaban MAGI, atau *Tambah ingatan*. MAGI tidak mengubah percakapan menjadi fakta permanen sendiri. Klaim agen hanya bisa disimpan sebagai catatan, bukan fakta pengguna.

**Satu hal dicatat otomatis:** setelah respons tahap B yang **lengkap**, posisi agen itu disimpan sebagai catatan miliknya, berlabel "posisi yang pernah dihasilkan" beserta sumber dan waktunya. Ini kutipan respons apa adanya (bukan ringkasan AI, bukan posisi saat ini); respons parsial atau terpotong tidak dicatat. Posisi baru menggantikan yang lama (ditandai nonaktif) di sesi yang sama.

**Yang masuk prompt:** agen menerima ingatan Bersama dan catatannya sendiri, **tidak pernah catatan agen lain**; tukar pendapat hanya lewat diskusi. Urutan seleksi: saring pemilik dan lingkup dulu, lalu relevansi (kata bermakna yang sama dengan pesan terbaru; fakta berlingkup sesi ini selalu ikut), lalu kebaruan, dipangkas ke anggaran (maks. ~300 token perkiraan). Ingatan dan riwayat dipangkas lebih dulu; pesan terbaru dan aturan inti tidak pernah dipotong. Isi ingatan dikirim sebagai data berlabel, bukan perintah; pesan terbaru selalu menang bila bertentangan. Id ingatan yang dipakai dicatat per respons dan bisa dilihat lewat *Ingatan dipakai*. Jawaban akhir hanya menerima fakta Bersama dan respons dari diskusi siklus itu, bukan catatan pribadi agen.

**Koreksi:** edit, nonaktifkan, atau hapus kapan saja. Perubahan berlaku mulai siklus berikutnya dan **tidak mengubah transkrip**. Menghapus hanya menghapus ingatan itu (percakapan sumbernya tetap). Fakta yang tampak bertentangan (kata yang sama, angka berbeda) ditandai dengan peringatan; ini perkiraan kasar, bukan deteksi semantik.

Terminal: `/ingatan`, `/fakta <sesi|semua> <teks>`, `/catatan <AGEN> <sesi|semua> <teks>`, `/lupakan <id>`, `/aktifkan <id>`, `/hapus-ingatan <id>`. Edit isi dilakukan di GUI.

## Arsitektur dan penamaan

| Nama | Peran | Kode |
|---|---|---|
| **MAGI** | aplikasi dan ruang diskusi | paket `magi` |
| **CENTRAL DOGMA** | pengatur diskusi: giliran, konteks, status, pembatalan, tahap C | `discussion.py`, `prompts.py`, `memory.py`; GUI: `gui/core.py` |
| **TERMINAL DOGMA** | penyimpanan inti: sesi, pesan, respons, jawaban akhir, ingatan | `store.py` (satu SQLite) |

Struktur: `src/magi/` (kode), `tests/` (tes), `eval/` (evaluasi kualitas), `tools/gui_check/` (pemeriksaan browser), `docs/screenshots/`, `bin/` (peluncur).

Setiap permintaan model berisi tepat dua pesan: `system` (profil satu agen aktif, atau prompt sintesis tanpa persona) dan `user` (pesan, riwayat, ingatan, tugas). `messages` dibuat baru per permintaan. Pendapat agen lain dan riwayat berada di pesan `user` sebagai data bertanda `<kutipan pembicara=...>`, bukan di `system`.

## Data dan lokasi berkas

| Apa | Lokasi |
|---|---|
| Database (sesi, respons, jawaban akhir, ingatan) | `~/.local/share/magi/magi.db` (`$XDG_DATA_HOME`, atau `--db`, `MAGI_DB`, atau `"db"` di konfigurasi) |
| Konfigurasi | `~/.config/magi/config.json` (`$XDG_CONFIG_HOME`, `MAGI_CONFIG`, atau `--config`) |
| Catatan instans GUI (port, token, pid; izin 0600) | `~/.local/state/magi/instance-*.json` (`MAGI_STATE_DIR`) |
| Profil persona | `src/magi/personas.toml`; timpa dengan `--personas`, `$MAGI_PERSONAS`, atau `./personas.toml` |

Database berisi percakapan dan ingatan pribadimu: **jangan di-commit** (`*.db` ada di `.gitignore`). Database lama (v0.1 sampai v0.3) dibuka apa adanya; skema bertambah lewat migrasi idempoten tanpa mengubah data lama. Sesi lama tidak diberi jawaban akhir.

`--debug-payload FILE` (default mati) menulis seluruh prompt, termasuk percakapanmu, ke berkas lokal berizin `0600`. Jangan dibagikan atau di-commit.

## Pengujian

```bash
PYTHONPATH=src:tests python3 -m unittest discover -s tests     # 228 tes, tanpa GPU dan tanpa model asli
node --test tests/gui_reducer.test.js                          # reducer GUI (8 tes)
```

Tes memakai klien Ollama palsu dan server HTTP palsu. **Tes ini membuktikan mekanisme** (urutan 7 panggilan, tidak ada tahap C setelah kegagalan, isolasi pesan dan identitas, kepemilikan dan lingkup ingatan, catatan agen lain tidak masuk prompt, anggaran konteks tidak memotong pesan terbaru, migrasi, kalkulator). **Konstruksi prompt yang benar tidak membuktikan model patuh**; kualitas dinilai terpisah di `eval/`.

Tiga hal lain dilaporkan terpisah dan tidak boleh dicampur:

- **Pemeriksaan browser** (Chrome headless, data tiruan): `tools/gui_check/README.md`. Terakhir 77/77 pemeriksaan lama dan 58/58 pemeriksaan v0.4 lulus; desktop, mobile (emulasi), zoom. Ada juga pemeriksaan GUI dengan **model asli** (`check_real.js`, 15/15).
- **Evaluasi kualitas jawaban model asli** (`eval/`, `qwen2.5:3b`): [EVALUATION.md](../EVALUATION.md), dengan angka mentah dan penyebutan keterbatasan.
- **Pengukuran kinerja**: waktu siklus median ±10 detik untuk 6 panggilan (3 ulangan × 8 kasus) dan ±13 sampai 14 detik dengan tahap C, RTX 4050 6 GB (EVALUATION.md §15.9).

## Masalah yang diketahui

Status terakhir (EVALUATION.md §16.6 dan §17.5; angka mentah dan penyebut ada di sana). Banyak kegagalan tampak sebagai batas kemampuan model 3B, bukan bug prompt atau aplikasi.

| Masalah | Status |
|---|---|
| Seleksi ingatan membuang preferensi gaya jawaban bila pesan tidak berbagi kata | **Fixed & verified** (request yang memuatnya 0/35 → 35/35) |
| Pilihan lingkup ingatan, penjelasan dampak, konfirmasi, lingkup wajib eksplisit di API; preferensi global sampai ke 7/7 request sesi baru | **Terverifikasi secara fungsi** |
| Teks tahap A curhat memaksa saran atau pertanyaan | **Membaik terbatas** (tidak lagi wajib; kepatuhan curhat belum andal) |
| Atribusi argumen dan perasaan | **Masih terbuka** |
| Pengambilalihan suara pengguna ("temanku", "waktuku") | **Masih terbuka** |
| Agen mengarang isi preferensi tersimpan | **Masih terbuka** |
| Klaim keliru tentang ketersediaan ingatan ("tidak ada ingatan") | **Masih terbuka** |
| Diminta didengarkan dulu, tetapi dibalas dengan saran | **Masih terbuka** |
| Istilah teknis "penulis pesan" bocor ke teks | **Masih terbuka** |
| Hitungan dan perbandingan salah | **Masih terbuka** |
| Fakta karangan; batasan pengguna ("tanpa utang") dilanggar | **Masih terbuka** |
| Kesalahan merambat lewat riwayat; jawaban akhir mengulang atau menambah kesalahan agen | **Masih terbuka** |
| Respons terpotong (siklus berhenti) | **Masih terbuka**, ±3-4% siklus |
| Persona menulis "Sebagai X" / identitas tertukar | **Belum dapat direproduksi** (1/533) |

Varian yang dievaluasi dan **tidak aktif** (mati secara bawaan): catatan status ingatan di prompt (`memory_note`), varian prompt "didengarkan dulu" (`listen_prompts`), kalkulator (`use_calc`), riwayat kalkulator (`calc_history`), anotasi konflik ingatan (`memory_conflict`). Penggantian frasa "penulis pesan" dibatalkan. Lainnya: ingatan dipilih lewat kecocokan kata, bukan makna; satu proses per database; Windows dan browser selain Chrome belum diuji.

## Lisensi

Belum dipilih; belum ada berkas `LICENSE`.

Dokumen lain: [README.md](../README.md), [ROADMAP.md](../ROADMAP.md), [CHANGELOG.md](../CHANGELOG.md), [EVALUATION.md](../EVALUATION.md).
