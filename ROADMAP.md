# ROADMAP

Status per 2026-12-22 (diperbarui untuk v0.4.0a1). Tanggal dan cakupan bisa berubah; ini bukan janji.

## v0.1: prototipe terminal (ada, belum dirilis sebagai tag)

Selesai dan teruji dengan tiruan Ollama: dua tahap, enam panggilan berurutan, SQLite, sesi, perintah `/`, deteksi respons terpotong dengan migrasi database, penyimpanan hanya respons lengkap, `--info`, `--debug-payload` (default mati).
Terbatas pada: inference nyata hanya diuji pada `qwen2.5:3b`; belum diuji di Windows.

## v0.2: Agent Reliability (SEDANG BERJALAN, belum selesai)

Prioritas yang ditetapkan: (1) tahap B menanggapi argumen agen yang benar; (2) tidak menyalin pendapat awal sebagai tanggapan; (3) identitas dan fakta pengguna konsisten; (4) jawaban ringkas dan natural (40–70 kata hanya pedoman).

Sudah:
- [x] Evaluasi kecil yang bisa diulang (`eval/`, 3 topik, fakta eksplisit, balasan susulan yang mengubah fakta, sesi baru per kasus) dan hasil mentah tersimpan.
- [x] Baseline `qwen2.5:3b` dan pengukuran derau pada kode identik (`EVALUATION.md`).
- [x] Perubahan terarah 1: target tanggapan tahap B ditetapkan. Tidak membaik, dibatalkan, diarsipkan.
- [x] Eksperimen 1 (pra-registrasi, scorer beku, penilaian manual buta): hapus contoh pembuka. Pembuka lebih beragam (27/54 → 5/54 untuk pembuka teratas; perbaikan gaya terbatas), tetapi "Sebagai …" kembali (0/108 → 7/106). Dibatalkan; prompt kembali ke baseline.

Belum (urut prioritas, berdasarkan temuan baseline):
- [ ] Suara pengguna: agen menyalin kalimat pengguna tanpa mengganti kata ganti ("pamanku"); 4 dan 13 dari ~105 respons pada dua run identik.
- [ ] Salah atribusi tahap B: 3 salah + 5 sebagian dari 18 (penilaian manual baseline rep 1).
- [ ] Pembuka seragam "Aku condong" (27/54 tahap A): penyebab diketahui (contoh pembuka di prompt), tetapi menghapusnya membawa "Sebagai …" kembali. Perlu pendekatan yang tidak memicu salah satunya; belum dikerjakan.
- [ ] Respons terpotong: 1–2 dari 18 siklus.
- [ ] Kepatuhan fakta: penalaran angka salah pada ±1/3 respons `pengeluaran` (13/36 dan 12/34 pada dua varian prompt, jadi tampaknya batas kemampuan model, bukan prompt). Fakta dikarang/dilanggar dan perubahan fakta salah dipakai (8/54) masih ada.
- [ ] Evaluasi lebih besar (≥10 ulangan per kasus) agar efek perubahan dapat dibedakan dari derau.

**Lekukan metodologi yang dipelajari:** pra-registrasi harus memuat pagar identitas ("Sebagai …", suara pengguna) sejak awal; derau antar-run pada kode identik besar sehingga selisih kecil tidak dihitung sebagai efek.

**Kriteria selesai v0.2 (usulan, belum disepakati):** perubahan yang dipertahankan harus memperbaiki metrik terkait di luar rentang derau pada evaluasi yang lebih besar, tanpa memperburuk metrik lain, dan hasil mentahnya disimpan. Tes mock yang lulus saja tidak cukup.

## v0.3: GUI (PROTOTIPE EKSPERIMENTAL, berfungsi; v0.2 tetap belum stabil)

Dibangun di atas `Discussion` + `Observer` + `Store` tanpa mengubah alur diskusi, prompt, atau model. Penamaan: MAGI (aplikasi), CENTRAL DOGMA (pengatur diskusi = `Discussion`), TERMINAL DOGMA (penyimpanan inti = `Store`/SQLite yang sama; tanpa database kedua).

Sudah (lihat EVALUATION.md §13): server localhost dengan token, satu siklus aktif, stream bertahap, Berhenti, error/terpotong, pemulihan setelah reload, sesi baru/lanjut/riwayat, pemilihan model, pengaturan tersimpan, launcher tanpa venv, label "Eksperimental", `magi` = GUI dan `magi chat` = terminal.

Redesain keterbacaan selesai (EVALUATION.md §14): satu alur percakapan, diagram unit kecil, sidebar bisa diciutkan, composer tetap terlihat, autoscroll yang menghormati pembacaan, responsif sampai zoom 200%.

Belum / known issues GUI: Firefox/Safari/Windows/pembaca layar/perangkat sentuh sungguhan belum diuji; navigasi Tab melewati seluruh daftar sesi; satu keadaan bersama untuk semua tab; polling bukan SSE; masalah perilaku agen (atribusi, suara pengguna, fakta, hitungan) belum dipastikan penyebabnya dan tidak dikoreksi oleh GUI.

## v0.4.0a1: jawaban akhir, ingatan, integrasi GUI+CLI (ALFA EKSPERIMENTAL; ada, belum stabil)

Selesai dan teruji (mekanisme; lihat EVALUATION.md §15 dan §16 untuk angka):
- [x] Baseline v0.4 yang bisa diulang dan penilai dibekukan (`eval/cases_v04.json`, `eval/score_v04.py`, `eval/score_synth.py`); delapan kasus (tiga lama + lima baru).
- [x] Dua kandidat perbaikan kualitas dievaluasi (batas dua terpakai). Hasil: format debat pada curhat **diperbaiki dengan bukti** (14/36 → 0/36 pada dua lari); yang lain **tidak terbukti** dan dibuang atau tidak diaktifkan.
- [x] Tahap C: jawaban akhir MAGI (7 panggilan), disimpan terpisah, tidak jalan setelah kegagalan/pembatalan/pemotongan, tidak ganda saat reload, sesi lama tetap tanpa jawaban akhir.
- [x] Ingatan: fakta bersama + catatan per agen, lingkup sesi/semua sesi, simpan hanya atas permintaan, posisi otomatis dari respons B lengkap, seleksi deterministik dengan anggaran, id ingatan dicatat per respons.
- [x] GUI: Jawaban MAGI, Salin, Lihat diskusi, tab Sesi/Ingatan dengan CRUD, "Ingatan dipakai", progres 7/6. CLI: sintesis dan perintah ingatan minimal.
- [x] `magi`/`magi gui`/`magi chat`, konfigurasi bersama (CLI > berkas > bawaan, termasuk `db`), pemakaian ulang instans GUI dengan verifikasi identitas, `magi install-launcher` tanpa menyentuh PATH.
- [x] Kalkulator aritmetika terbatas (`calc.py`) dengan tes; **mati secara bawaan** (belum dievaluasi terhadap model).

## Stabilisasi 0.4.0a1 (selesai sebagian; versi tetap alfa)

Dikerjakan sebelum fitur baru atau publikasi (EVALUATION.md §16): baseline dibekukan, audit mekanisme (tidak ada bug penyimpanan/status/GUI ditemukan selain klasifikasi curhat), tujuh kandidat perbaikan kualitas diuji, dua diadopsi (teks tahap B curhat, leksikon curhat; keduanya "membaik tetapi belum selesai"), sisanya ditolak dengan bukti.

Status issue (ringkas):
- **Masih terbuka:** atribusi tahap B non-curhat (≈58% benar), suara pengguna, penyalinan, batasan pengguna ("tanpa utang") dilanggar, perubahan fakta tidak diterapkan, hitungan dan perbandingan salah, sintesis mengulang atau menambah kesalahan, respons terpotong (3-4% siklus).
- **Membaik tetapi belum selesai:** curhat berformat keputusan (debat bocor 3/108 → 0/108; deteksi curhat baru hanya 7/10), perasaan dialamatkan ke agen lain pada tahap B (10/54 → 1/54 dan 6/54), sintesis menyapa pengguna dengan nama agen.
- **Belum dapat direproduksi:** identitas persona tertukar ("Sebagai X" 1/533).

Langkah berikutnya yang disarankan, urut:
1. Evaluasi lebih besar (>= 10 ulangan per kasus) dengan pelabelan manual buta, sebelum mengubah prompt lagi.
2. Uji model yang lebih besar (ini v0.5): sebagian besar kegagalan yang tersisa tampak sebagai batas kapasitas model 3B.
3. Rapikan kebocoran "penulis pesan" di teks curhat (satu eksperimen).
4. Perbesar set penahan deteksi curhat; jangan menyetel pada set itu.
5. Bila kalkulator dipertimbangkan sebagai bawaan: evaluasi pada pesan nyata dan perlakukan hasilnya sebagai data.
6. Dukungan platform (Windows, browser lain, perangkat sentuh) dan lisensi (keputusan pemilik) tetap belum.

### Stabilisasi lanjutan (EVALUATION.md §17)
- Selesai: lingkup ingatan di dialog; preferensi gaya selalu ikut seleksi; teks A curhat tidak memaksa saran.
- Dibatalkan: catatan status ingatan di prompt; varian prompt "didengarkan dulu" (default mati, kode tetap ada).
- Berikutnya: perlu model lebih besar atau pelabelan manual buta untuk atribusi perasaan; "didengarkan dulu" dan "jangan mengarang ingatan" belum punya perbaikan yang terbukti.

### Persiapan publikasi (dokumentasi saja)
- README berbahasa Inggris, title card, tangkapan layar baru, audit privasi (EVALUATION.md §17.7). Belum ada commit, tag, atau rilis; lisensi belum dipilih.

## v0.5 (target, belum dimulai): beberapa model

Teaser "EPISODE: 05, DIFFERENT MINDS" di README berstatus **PLANNED**; belum ada dukungan beberapa model.

Perbandingan dan pemilihan beberapa model (termasuk model berbeda per persona atau per tahap). Di luar cakupan v0.4: tidak ada pemilihan model per agen, tidak ada pengunduhan model otomatis.

## Belum dijadwalkan

- Pengujian Windows.
- Opsi sampling terkunci untuk evaluasi terkontrol.

Di luar cakupan: framework multi-agent, layanan cloud, telemetri.
