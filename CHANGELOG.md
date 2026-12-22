# CHANGELOG

Format mengikuti [Keep a Changelog](https://keepachangelog.com/). Versi saat ini `0.4.0a1` (alfa eksperimental); belum ada tag atau rilis.

## [Unreleased] persiapan publikasi (versi tetap 0.4.0a1; belum ada commit, tag, atau rilis)

Hanya dokumentasi, aset, dan tes/skrip pendukung; kode aplikasi tidak diubah. Lihat EVALUATION.md §17.7.

### Added
- README berbahasa Inggris dengan title card `docs/assets/magi-title.svg` dan teaser `docs/assets/magi-teaser-ep05.svg` (DIRENCANAKAN, bukan fitur); catatan desain Indonesia dipindahkan ke `docs/DESIGN.id.md`.
- Tangkapan layar baru dari GUI saat ini dengan data fiktif (`docs/screenshots/`), dibuat oleh `tools/gui_check/screenshots.js`.

### Changed
- Kalimat uji di tes dan skrip browser diganti kalimat fiktif (audit privasi); metadata paket: deskripsi berbahasa Inggris dan URL repositori.
- `.gitignore` mengecualikan seluruh `eval/results/` (hasil mentah; salinan lokal dipertahankan), dua berkas kasus turunan percakapan nyata, tangkapan layar lama, dan `*.jsonl`. Ditambah `eval/README.md` (reproduksibilitas dan keterbatasan verifikasi).

## [Unreleased] stabilisasi lanjutan (versi tetap 0.4.0a1)

Bukti dan status per issue: EVALUATION.md §17.

### Added
- Dialog ingatan: pilihan "Sesi ini" / "Semua sesi" yang terlihat, petunjuk preferensi (hanya menawarkan), konfirmasi pemilik dan lingkup; lingkup wajib eksplisit di API. Ingatan lama tidak diubah.
- "Ingatan dipakai" memuat jenis, pemilik, lingkup; label "Tanpa ingatan" pada jawaban akhir tanpa ingatan terkirim.
- Opsi `--debug-payload FILE` (opt-in, 0600) merekam payload aktual; dipakai tes dan evaluasi.
- Opsi eksperimen MATI secara bawaan: `Discussion(memory_note=True)` (catatan status ingatan di prompt), `Discussion(listen_prompts=True)` + `kinds.wants_listening/listening_mode` (varian prompt "didengarkan dulu"). Keduanya dievaluasi dan tidak diadopsi.

### Changed
- Preferensi gaya jawaban (fakta buatan pengguna, pola sempit) selalu ikut seleksi ingatan; sebelumnya terbuang bila pesan tidak berbagi kata.
- Teks tahap A curhat tidak lagi mewajibkan saran atau pertanyaan.

### Fixed
- Preferensi lintas sesi sampai ke 7/7 request sesi baru (payload aktual).

## [Unreleased] stabilisasi 0.4.0a1 (versi TIDAK dinaikkan; masih alfa eksperimental)

Fokus: memperbaiki kesalahan yang sudah diketahui sejauh terbukti. Bukti, angka, dan status per issue: EVALUATION.md §16.

### Changed
- **Tahap B untuk pesan curhat** (`prompts._B_CURHAT`): menegaskan bahwa perasaan dan fakta milik penulis pesan, bukan pembicara lain. Format debat bocor pada curhat 3/108 → 0/108; perasaan dialamatkan ke agen lain pada tahap B 10/54 → 1/54 dan 6/54 (dua lari, derau besar); bacaan manual 5/12 → 2/12. Biaya: istilah "penulis pesan" bocor ke teks (0 → 3/12).
- **Leksikon deteksi curhat** (`kinds.py`) diperluas: recall 22/30 → 30/30 pada set yang dipakai merancangnya, **tetapi 7/10 → 7/10 pada set penahan** (tidak terbukti menggeneralisasi); tanpa salah-positif (0/30, 0/10).

### Added
- Opsi eksperimen yang **mati secara bawaan**: `Discussion(calc_history=True)` (hasil hitung dari dua pesan sebelumnya), `Discussion(memory_conflict="annotate"|"drop")` (ingatan yang bertentangan dengan pesan terbaru; `memory.conflicts_with_message`). Keduanya dievaluasi dan tidak diadopsi (EVALUATION.md §16.4).
- Alat evaluasi: `eval/cases_v05.json` (21 kasus; 7 validasi + 4 kalkulator + 2 ingatan baru), `eval/score_v05.py` (penilai dibekukan: vonis hitungan, angka kunci, curhat, hubungan sintesis-agen), `eval/score_v05b.py` (pasca-baseline), `eval/replay_synth.py` + `eval/synth_variants.py` (memutar ulang hanya tahap C dari diskusi yang sama), `eval/check_kinds.py`, `eval/kinds_labeled.json`, `eval/kinds_holdout.json`, `eval/baseline_freeze.json`, opsi `--only`, `--memory-conflict`, `--calc-history` di `run_eval.py`, ingatan awal per kasus.
- `tools/gui_check/check_real.js`: pemeriksaan GUI dengan **model asli** (9/9).
- 13 tes baru (total 200 Python + 8 node): invarian sintesis hanya memuat respons siklus itu, batal dan gagal pada tiap dari tujuh panggilan, catatan tergantikan, pesan terbaru tidak terpotong, tabel konflik ingatan, klasifikasi pada set berlabel, petunjuk tahap B per jenis.

### Fixed
- Pesan curhat yang tidak terdeteksi karena leksikon sempit (lihat Changed; perbaikan hanya terbukti pada set perancangan).

### Tried and not adopted (hasil di EVALUATION.md §16.4)
- Sapaan sintesis tanpa vokatif (`sapaan`), pesan penulis di akhir (`pesan_akhir`), hanya respons tahap B (`hanya_b`), aturan angka/ketidaksepakatan (`aturan_angka`): tidak ada perbaikan vonis di luar derau; `pesan_akhir` memperburuk sapaan; `sapaan` menaikkan pembuka meta.
- Ingatan bertentangan ditandai atau tidak dikirim: nilai lama berkurang, vonis benar juga turun.
- Kalkulator diaktifkan: angka kunci lebih sering muncul, vonis tidak membaik. Tetap mati.
- Teks tahap B curhat bentuk baku (C-2): format debat kembali (15/105).

### Known issues (status)
Lihat EVALUATION.md §16.6: atribusi non-curhat, suara pengguna, penyalinan, batasan pengguna, perubahan fakta, hitungan, sintesis yang mengulang kesalahan, dan terpotong **masih terbuka**; curhat (format dan salah-alamat) dan sapaan sintesis **membaik tetapi belum selesai**.

## [Unreleased] 0.4.0a1: jawaban akhir, ingatan, integrasi GUI dan CLI (alfa eksperimental)

Kualitas jawaban model kecil **belum andal**; lihat EVALUATION.md §15 untuk angka, kegagalan, dan status tiap masalah v0.2.

### Added
- **Tahap C, Jawaban MAGI** (`Discussion`): satu panggilan ketujuh setelah enam respons lengkap, permintaan baru tanpa identitas persona (`prompts.synth_system_prompt`). Disimpan terpisah (tabel `syntheses`, satu per siklus), tidak dijalankan setelah kegagalan/pembatalan/pemotongan tahap A/B, jawaban terpotong disimpan `truncated` (bukan jawaban lengkap), siklus ditandai `failed` bila tahap C gagal sementara enam respons tetap tersimpan, tidak ganda saat reload, sesi lama tidak disintesis otomatis. Batas keluaran 3x `--num-predict`.
- **Ingatan** (`memory.py`, tabel `memories`, `memory_use`): fakta bersama dan catatan per agen, lingkup sesi/semua sesi, simpan hanya atas permintaan, posisi agen dicatat otomatis hanya dari respons tahap B yang lengkap (kutipan, bukan ringkasan), seleksi deterministik (saring pemilik+lingkup, relevansi kata, kebaruan) dengan anggaran, id ingatan tercatat per respons, ingatan sebagai data (bukan instruksi), CRUD dan peringatan konflik kasar.
- **Penyesuaian jenis pesan** (`kinds.py`): klasifikasi deterministik tanpa panggilan model; hanya curhat yang mengubah petunjuk tugas (lihat Fixed).
- **Kalkulator terbatas** (`calc.py`): aritmetika eksplisit dengan format angka Indonesia (Decimal, tanpa `eval`), menolak input ambigu atau satuan tak cocok. Tes ketat. `Discussion(use_calc=True)` menambah blok hasil hitung; **mati secara bawaan** dan belum dievaluasi terhadap model.
- **GUI:** kartu *Jawaban MAGI* dengan *Salin jawaban*, *Lihat diskusi* (tidak menutup sendiri), progres 7 (6 untuk sesi lama), "Menyusun jawaban akhir", tab **Sesi/Ingatan** di TERMINAL DOGMA (filter pemilik, nonaktif, tambah, edit, nonaktifkan, hapus dengan konfirmasi, sumber, peringatan konflik, teks panjang dipangkas dengan *Selengkapnya*), *Simpan ke ingatan* dari pesan/respons/jawaban, *Ingatan dipakai* per respons.
- **CLI:** tahap C dan `/history` menampilkan jawaban MAGI; `/ingatan`, `/fakta`, `/catatan`, `/lupakan`, `/aktifkan`, `/hapus-ingatan`; `magi install-launcher` (tanpa mengubah PATH, tidak menimpa berkas asing); `--config` dan `--new-instance`.
- **Konfigurasi bersama** GUI dan terminal (CLI > berkas > bawaan), kunci `db` di berkas konfigurasi (tidak bisa diubah dari halaman web); `magi chat` memakai model/konteks/batas output tersimpan.
- **Satu instans per database** (`instance.py`): catatan instans berizin 0600, pemakaian ulang GUI hanya setelah identitas terverifikasi lewat `/api/identity`; `magi chat` menolak database yang sedang dipakai GUI. Endpoint `/api/memory*`, `/api/identity`.
- Evaluasi: `eval/cases_v04.json` (3 kasus lama + 5 baru), `eval/score_v04.py`, `eval/score_synth.py` (penilai dibekukan), `eval/real_memory_check.py`, opsi `--synthesis/--memory/--calc` di `run_eval.py`, hasil mentah `eval/results/v04-*.json`.
- Tes: `test_synthesis.py`, `test_memory.py`, `test_calc.py`, `test_kinds.py`, `test_gui_memory.py`, `test_cli_v04.py`, reducer tahap C, konsistensi versi (187 tes Python + 8 tes node). Pemeriksaan browser: `tools/gui_check/check_v04.js` (47) dan `check_gui.js` (77).

### Changed
- `magi chat` kini membaca berkas konfigurasi (sebelumnya hanya argumen); default tetap sama bila berkas tidak ada.
- Satu siklus = 7 panggilan (6 untuk sesi lama). Prompt tahap A/B menerima blok ingatan opsional (kosong = identik dengan sebelumnya).
- GUI: sidebar 272 px (tab), status "selesai" tidak diulang per respons dan tidak di pesan pengguna, CENTRAL DOGMA satu baris dengan elipsis (tidak melompat saat berjalan), tombol *Ingat* ringkas di respons.
- Skema: tabel baru `syntheses`, `memories`, `memory_use`; kolom `cycles.has_synth`. Migrasi idempoten (`CREATE IF NOT EXISTS` + `ALTER` bersyarat); data lama tidak disentuh; diuji pada skema v0.3 dan pada salinan database nyata.
- Prompt sintesis direvisi sekali (v1 -> v2, lihat EVALUATION.md §15.5).
- `eval/run_eval.py` mencatat jalur kode tanpa nama pengguna lokal; hasil lama dibersihkan dengan penggantian teks `/home/<pengguna>` -> `~`.
- README ditulis ulang untuk GitHub.

### Fixed
- Format debat dipaksakan pada pesan curhat ("syarat yang akan mengubah posisiku"): 14/36 -> 0/36 respons pada dua lari terpisah, dikonfirmasi bacaan manual. **Ada kompensasi:** pada tahap B curhat, perasaan sering dialamatkan ke agen yang salah (lihat Known issues).
- `GET /api/memory?owner=<tak dikenal>` memutus koneksi tanpa respons (ditemukan tes); kini 400.
- Layout CENTRAL DOGMA meluap secara horizontal pada lebar 1024 px setelah perubahan CSS (ditemukan pemeriksaan browser); kini membungkus di bawah 1180 px.
- Panel Ingatan: catatan posisi otomatis (±600 karakter) memenuhi seluruh panel; kini dipangkas 4 baris dan ingatan buatan pengguna diurutkan lebih dulu.

### Tried and not adopted
- **Kandidat 1** (petunjuk tugas khusus untuk fakta, keputusan, ide, curhat): hanya curhat terbukti; fakta/keputusan/ide tidak membaik secara andal (saran utang 8/70 -> 16/72, nilai lama 5 -> 13) dan dibuang. Arsip: `eval/variants/v04_c1_prompts_all_kinds.py.txt`.
- **Prompt sintesis v1**: pembuka meta 15/30, "pengguna" 21/30, "Anda" 9/30; diganti v2 (3/29, 14/29, 3/29). Aturan keputusan yang dibekukan sebelum pengujian **tidak terpenuhi sepenuhnya** (syarat "siklus gagal/terpotong tidak naik" gagal: 2 jawaban terpotong pada batas 440 token). v2 dipilih sebagai penyimpangan yang dicatat, dengan batas keluaran dinaikkan ke 660 token. Arsip v1: `eval/variants/v04_synth_v1_prompts.py.txt`.

### Known issues
Lihat README (Masalah yang diketahui), EVALUATION.md §15, dan ROADMAP.md. Ringkasnya: atribusi, suara pengguna, sebutan "pengguna", hitungan dan kepatuhan fakta, penyalinan, terpotong, dan kualitas jawaban akhir model 3B **masih terbuka**; atribusi tahap B pada curhat memburuk.

### Notes
- Tidak ada commit, tag, atau push yang dilakukan. Direktori proyek bukan repositori Git saat pekerjaan ini selesai.

## [Unreleased] sebelum 0.4.0a1

### v0.3: GUI eksperimental (prototipe; v0.2 tetap belum stabil)

#### Added
- `magi` (atau `magi gui`) membuka GUI lokal; `magi chat` membuka terminal (opsi lama tetap berlaku di `magi chat`). Opsi GUI: `--port`, `--no-browser`, `--config`.
- Paket `magi.gui`: `core.py` (`AppCore`: satu siklus aktif, kejadian bertahap, pembatalan, pemulihan setelah reload, sesi, model, pengaturan), `server.py` (server HTTP stdlib, loopback saja, token → cookie HttpOnly/SameSite=Strict, validasi Host/Origin/header kustom, CSP ketat, berkas statis daftar putih), `static/` (HTML/CSS/JS tanpa dependensi; rendering teks aman dengan `textContent`).
- Panel **CENTRAL DOGMA** (status diskusi) dan **TERMINAL DOGMA** (sesi, riwayat, lanjutkan). Formasi REI/SHINJI/ASUKA. Label "EKSPERIMENTAL" dan keterangan singkat; detail masalah di Bantuan.
- Konfigurasi tersimpan (`magi/config.py`, JSON atomik, tervalidasi; endpoint GUI hanya localhost). Launcher tanpa venv: `bin/magi`, `bin/magi.cmd`, `bin/magi.ps1`.
- `Discussion(cancel=...)` dan `Discussion.check_fits()`; `OllamaClient.abort_active()`; `Store` aman lintas-thread (kunci + `check_same_thread=False`). Perilaku terminal tidak berubah.
- Tes: `test_gui_core.py`, `test_gui_server.py`, `test_gui_misc.py`, `gui_reducer.test.js` (118 tes Python total).

#### Changed (redesain keterbacaan GUI)
- Tampilan baru: latar solid (hapus pola belah ketupat), palet `#0B1010/#141C1C/#E8EFEB/#F2B544`, header agen berwarna besar dihapus; formasi segitiga berisi paragraf diganti diagram tiga unit kecil (nama + status) di bar CENTRAL DOGMA; jawaban agen jadi satu alur vertikal "Pendapat awal" → "Tanggapan" berurutan sesuai giliran, 16 px / line-height 1,6, lebar ±70ch; tahap bisa diciutkan manual (tidak saat berjalan).
- Header ringkas (badge Eksperimental, status koneksi, model, Pengaturan, Bantuan); sidebar TERMINAL DOGMA 232 px bisa diciutkan/jadi drawer; memilih sesi membuka riwayat dan melanjutkannya; path database dipindah ke Pengaturan; penjelasan panjang dipindah ke Bantuan.
- Composer selalu terlihat: Enter kirim, Shift+Enter baris baru, input tidak di-disable saat berjalan (fokus terjaga), Berhenti menggantikan Kirim.
- Streaming inkremental (pembaruan ≤ ±7×/dtk, riwayat tidak dirender ulang), autoscroll hanya bila dekat dasar, tombol "↓ Pesan baru".
- Aksesibilitas: cincin fokus, skip-link, Escape + pengembalian fokus, target 44 px, status berteks (tidak hanya warna), live region hanya untuk perubahan status, `prefers-reduced-motion`, `color-scheme: dark`.
- Responsif: drawer pada ≤ 900 px, bar status memadat pada viewport pendek, tanpa gulir halaman/horizontal sampai zoom 200%.
- Backend, database, CLI, launcher, prompt, dan model tidak berubah.

#### Added (redesain)
- `tests/test_gui_contrast.py` (kontras palet dibaca dari CSS, larangan dekorasi, tipografi); `tools/gui_check/` (verifikasi browser dengan server tiruan dan database mock); `docs/screenshots/`.
- Reducer: `order` per tahap (urutan giliran) untuk tampilan live dan tersimpan.

#### Fixed (ditemukan saat verifikasi browser)
- Live region menambah tinggi gulir halaman 1 px (scrollbar halaman); scrollbar bawaan terang; kolom diagram melebar mengikuti isi.

#### Notes
- Nama MAGI / CENTRAL DOGMA / TERMINAL DOGMA hanya label; tidak ada database kedua, tidak ada perubahan atau pemindahan berkas/tabel, `Discussion` dan `Store` tidak diganti namanya. Ingatan pribadi agen belum tersedia (target v0.4).
- Prompt baseline dipertahankan (`prompts.py` `2381fb4ef80e`). Atribusi dan suara pengguna dinyatakan sebagai masalah perilaku dengan penyebab belum dipastikan.
- Versi paket tetap `0.1.0` pada saat v0.3 ditulis (kini 0.4.0a1); belum ada tag/rilis.

### v0.2 (Agent Reliability, belum selesai)

### Added
- `eval/`: evaluasi kecil (3 topik, fakta eksplisit, balasan susulan yang mengubah fakta), runner (`run_eval.py`, sesi baru per kasus, respons asli disimpan), penilai proxy (`score.py`), hasil mentah (`eval/results/`), arsip varian yang dibatalkan (`eval/variants/`). Tes: `tests/test_eval.py` (metadata penilaian tidak masuk prompt; sesi baru per kasus; penilai).
- `EVALUATION.md`, `ROADMAP.md`, `CHANGELOG.md`.
- Alat evaluasi tambahan: `eval/ab_run.py` (varian berselang-seling, urutan acak bersampel seed), `eval/merge.py`, `eval/blind.py` (penilaian manual dengan label disamarkan + uji eksak Fisher eksploratif); `eval/run_eval.py` mencatat versi Ollama, digest model, hash kode, dan hash scorer; `MAGI_SRC` untuk memilih salinan kode yang dievaluasi.
- `--info` (lokasi paket, profil persona, database, hash prompt) dan `--debug-payload FILE` (default mati; menyimpan payload request lokal, `0600`, dengan peringatan bahwa isinya percakapan).
- Penanda `done_reason` dibaca; respons terpotong (`length`) disimpan berstatus `truncated`, tidak dipakai sebagai pendapat lengkap, siklus dihentikan terkendali tanpa retry. Kolom `responses.status` dengan migrasi otomatis database lama.
- Field opsional `focus` pada profil persona.

### Changed
- Prompt persona disusun ulang: lebih pendek (~700–750 token perkiraan per agen), satu identitas aktif per request, pendapat agen lain dan riwayat sebagai `<kutipan pembicara=… tahap=…>` di pesan pengguna (bukan system/assistant), teks kutipan dinetralkan, aturan fakta pengguna sebagai batas dan "aku = persona, kamu = pengguna". Target panjang 40–70 kata (pedoman).
- Larangan harfiah "jangan dibuka dengan 'Sebagai …'" dihapus karena justru memancing frasa itu pada model uji (lihat README); diganti penjelasan positif.
- `--ctx` di bawah ~3072 ditolak dengan pesan "konteks terlalu kecil" (prompt sistem lebih panjang dari prototipe awal).

### Removed
- Contoh nada per persona (`example_a`/`example_b`); field lama di profil pengguna diabaikan.

### Tried and reverted
- **Eksperimen 1:** hapus contoh pembuka ("Aku condong …") dari prompt sistem. Pembuka tahap A teratas 27/54 → 5/54 (perbaikan gaya terbatas), tetapi pembukaan "Sebagai …" kembali 0/108 → 7/106; atribusi, suara pengguna, penyalinan, dan penalaran angka tidak berubah secara bermakna. Prompt dikembalikan ke baseline. Detail: `EVALUATION.md` §11; arsip: `eval/variants/no-example-opener.md`.
- Target tanggapan tahap B ditetapkan per agen (dua iterasi). Tidak membaik; suara-pengguna naik pada iterasi 2 dan terpotong lebih sering. Detail di `EVALUATION.md` §6; arsip di `eval/variants/target-assignment.md`.

### Known issues
Lihat `EVALUATION.md` §5 dan §7 dan `ROADMAP.md`.

## [0.1.0], prototipe awal (belum ditag)

- Aplikasi terminal MAGI: tiga persona (SHINJI, ASUKA, REI) dengan satu model Ollama lokal secara bergiliran, dua tahap (pendapat awal terpisah, lalu tanggapan), enam panggilan berurutan.
- Klien Ollama dengan streaming dan parser NDJSON tahan potongan jaringan, Ctrl+C terkendali.
- Penyimpanan SQLite (sesi, siklus, respons, status), perintah `/help /new /sessions /load /history /personas /model /exit`.
- Profil persona dalam `personas.toml`.
