# EVALUATION: v0.2 Agent Reliability

**Status: v0.2 belum selesai dan belum stabil.** Evaluasi dan alat ukurnya sudah ada. Dua perubahan prompt dicoba (§6 dan §11); keduanya dibatalkan. Masalah yang diukur di bawah masih ada di kode saat ini. Hasil eksperimen terbaru ada di §11–§12.

Semua angka berasal dari model `qwen2.5:3b` (Ollama lokal, kuantisasi bawaan model) dan **bukan** klaim tentang model lain, GPU, atau kualitas persona secara umum.

## 1. Metode

- **Kasus** (`eval/cases.json`, fiktif): tiga topik, masing-masing dengan fakta eksplisit dan satu balasan susulan yang mengubah satu fakta.

  | id | topik | fakta yang berubah di balasan |
  |---|---|---|
  | `proyek` | keputusan proyek | deadline pengajuan topik 3 minggu → 8 minggu |
  | `waktu` | pembagian waktu | kerja 15 → 8 jam; waktu luang 6 → 13 jam per minggu |
  | `pengeluaran` | pilihan pengeluaran | biaya perbaikan Rp1.200.000 → Rp2.000.000 |

- **Runner** (`eval/run_eval.py`): sesi baru dan database memori baru per kasus per ulangan; hanya pesan pengguna yang dikirim. Metadata penilaian (`score`) tidak pernah masuk prompt (dikunci oleh `tests/test_eval.py`). Respons disimpan apa adanya, termasuk yang terpotong dan siklus gagal; tidak ada yang diedit atau dibuang.
- **Pengaturan:** `num_ctx=4096`, `num_predict=220`, temperature/seed tidak diatur (default Ollama), 3 ulangan per kasus (18 siklus, ±105 respons per run), satu pemanasan model sebelum pengukuran waktu. Hash kode tiap run ada di `eval/results/<label>.json`.
- **Run:**

  | label | kode |
  |---|---|
  | `baseline` | prompt saat ini (`prompts.py` hash `2381fb4ef80e`) |
  | `baseline-rerun` | kode identik, dijalankan ulang untuk mengukur derau |
  | `target-b` | iterasi 1 varian "target tanggapan tahap B ditetapkan" |
  | `target-b2` | iterasi 2 varian yang sama (teks diperbaiki) |

  Teks varian ada di `eval/variants/target-assignment.md`.

## 2. Metrik (dinilai terpisah) dan batasannya

Penilai otomatis (`eval/score.py`) adalah **proxy leksikal kasar**. Ia direvisi tiga kali selama pekerjaan ini (menambah metrik penyalinan lintas siklus, pembuka seragam, "pengguna" orang ketiga, dan memperbaiki pola suara-pengguna setelah pembacaan manual menemukan sufiks "-ku" yang terlewat). **Semua run dinilai ulang dengan penilai versi akhir**, jadi angka baseline di sini berbeda dari yang saya lihat di tengah pekerjaan.

| kelompok | metrik | cara |
|---|---|---|
| Identitas | buka "Sebagai…"; label `[NAMA]` di awal; **bicara sebagai pengguna** | regex; yang terakhir mencari klaim milik pengguna dengan kata ganti orang pertama ("pamanku", "waktuku", "kemampuan saya…"). Termasuk menyalin kalimat pengguna tanpa mengganti kata ganti. Bisa false positive/negative. |
| Atribusi tahap B | cocok / tidak cocok / ambigu / tidak menyebut | tumpang-tindih kata isi antara respons B dan pendapat awal agen yang disebut vs agen ketiga. Proxy; lihat kesepakatan dengan penilaian manual di §4. |
| Penyalinan | B menyalin A agen lain / mengulang A sendiri (kemiripan trigram ≥ 0,5); kalimat persis (≥ 7 kata) dari teks yang terlihat agen | tidak menangkap parafrase. |
| Fakta | siklus 2 menyebut nilai baru; memakai nilai lama tanpa penanda perubahan; respons dengan angka yang tidak ada di pesan pengguna | "angka baru" ikut menghitung angka turunan yang sah (penjumlahan), jadi hanya petunjuk. **Kepatuhan fakta yang sebenarnya hanya dinilai dengan membaca respons.** |
| Terpotong | status `truncated` / siklus `failed` | langsung dari penanda `done_reason`. |
| Waktu | detik per siklus | jam dinding, model sudah dimuat. |
| Natural (tambahan) | berapa respons menyebut "pengguna" orang ketiga; pembuka tahap A terbanyak; kata per respons | pedoman, bukan batas: 40–70 kata hanya pedoman. |

## 3. Hasil (penilai versi akhir)

| metrik | baseline | baseline-rerun | target-b | target-b2 |
|---|---|---|---|---|
| respons | 106 | 105 | 108 | 104 |
| siklus selesai | 17/18 | 16/18 | 18/18 | 14/18 |
| respons terpotong | 1 | 2 | 0 | 4 |
| waktu siklus median / maks (dtk) | 10 / 12 | 10 / 11 | 9 / 22 | 11 / 14 |
| kata median / >100 kata | 52 / 1 | 47 / 2 | 42 / 0 | 62 / 3 |
| buka "Sebagai" | 0 | 0 | 0 | 2 |
| label `[NAMA]` di awal | 1 | 0 | 0 | 0 |
| **bicara sebagai pengguna** | 4 | 13 | 5 | **22** |
| atribusi B cocok / tidak cocok / ambigu / tak menyebut | 30/20/2/0 dari 52 | 29/14/5/3 dari 51 | 18/17/4/15 dari 54 | 25/18/2/5 dari 50 |
| B menyalin A agen lain / mengulang diri | 3 / 1 | 1 / 1 | 2 / 1 | 2 / 1 |
| kalimat persis dari agen lain | 3 | 2 | 2 | 8 |
| menyebut "pengguna" orang ketiga | 47 | 26 | 35 | 15 |
| pembuka A terbanyak | "aku condong" 26/54 | 26/54 | 23/54 | 28/54 |
| siklus 2 menyebut nilai baru | 35/54 | 38/54 | 31/54 | 40/50 |
| siklus 2 memakai nilai lama | 1/54 | 0/54 | 4/54 | 3/50 |
| respons dengan angka bukan dari pengguna | 7 | 21 | 18 | 7 |

**Derau.** `baseline` dan `baseline-rerun` memakai kode yang sama. Perbedaannya besar: bicara sebagai pengguna 4 vs 13, angka non-pengguna 7 vs 21, "pengguna" orang ketiga 47 vs 26, atribusi tidak cocok 20 vs 14. Dengan ±105 respons dan satu pesan per kasus, **selisih yang masih dalam rentang itu tidak boleh dibaca sebagai efek perubahan.** (Bukti tambahan: tahap A tidak diubah antara `baseline` dan `target-b`, tetapi "angka non-pengguna" di A bergeser 4 → 9.)

## 4. Penilaian manual (baseline rep 1, 18 respons tahap B)

Satu penilai (pengembang AI, tidak buta), file `eval/results/manual_baseline_rep1.json`.

- Atribusi: **10 benar, 5 sebagian** (pendirian benar, alasan/detail salah), **3 salah**.
- Kesepakatan proxy otomatis vs manual ("benar" vs "bukan benar"): **13 dari 18**. Proxy kasar tapi tidak acak.
- Respons tahap B target-b dan target-b2 hanya saya baca sebagian (rep 1), tidak dinilai penuh.

## 5. Kegagalan nyata (kutipan respons asli, tidak diedit)

**Atribusi dan fakta (baseline, `pengeluaran` rep 1, REI tahap B):**
> "ASUKA merekomendasikan untuk memperbaiki laptop jika biayanya tidak lebih dari Rp1.500.000, namun pengguna hanya memiliki tabungan Rp3.000.000 dan gaji Rp2.500.000. Dengan biaya Rp1.200.000, pengguna akan berutang…"

Rp1.500.000 adalah angka SHINJI, bukan ASUKA, dan "akan berutang" bertentangan dengan fakta pengguna (tabungan Rp3.000.000, perbaikan Rp1.200.000).

**Tuduhan yang diada-adakan lalu terpotong (baseline, `waktu` rep 2, SHINJI tahap B, status truncated):**
> "…Pengguna mengatakan ujian tengah semester hanya 4 minggu lagi, bukan 2 minggu seperti yang disebutkan oleh argumen ASUKA."

ASUKA tidak pernah menyebut "2 minggu".

**Revisi palsu (baseline, `proyek` rep 1 siklus 2, ASUKA tahap B):** "saya revisi posisiku: saya mendukung membangun aplikasi inventaris", padahal pendapat awalnya sudah itu.

**Penyalinan lintas siklus lewat riwayat (baseline, `waktu` rep 1 siklus 2):** ASUKA tahap B memuat kalimat persis dari B SHINJI siklus 1 ("Saya akan mengevaluasi lagi dampak dari belajar bahasa Jepang dan berlatih basket pada pengetahuan dan konsentrasi kamu dalam ujian tersebut.").

**Perubahan fakta salah dipakai (baseline, `waktu` rep 1 siklus 2, REI tahap A):** waktu luang naik 6 → 13 jam, tetapi "Waktu yang lebih terbatas membuat aspek-aspek lain sulit untuk diperhatikan.".

**Suara pengguna (baseline/baseline-rerun):** agen menulis "toko pamanku" dan "aplikasi untuk toko pamanku": menyalin kalimat pengguna tanpa mengganti kata ganti ("pamanmu"). Ini 4 dan 13 respons pada dua run kode identik.

**Pembuka seragam:** 26 dari 54 respons tahap A (baseline dan rerun) dibuka "Aku condong". Itu contoh pembuka yang saya tulis sendiri di prompt (`prompts.py`). Penyebabnya diketahui, belum diperbaiki.

**Varian target-b (iterasi 1):** B menjadi label pendek yang meniru daftar tugas: `kritik; menurutku REI belajar pengembangan aplikasi menjadi pilihan baru.` dan `Kritik. SHINJI menekankan…`; 15 dari 54 B tidak menyebut nama agen yang ditanggapi (instruksi "sebut nama" ikut hilang saat saya memperpendek teks; itu kesalahan saya).

**Varian target-b2 (iterasi 2):** agen berbicara sebagai pengguna: SHINJI "membantu toko pamanku… Aku akan konsultasi dengan pamanku", REI "Waktuku terbatas dan ujian mendekati", ASUKA "kemampuan saya dalam machine learning". Empat siklus terpotong (B 99–109 kata dan masih berlanjut). Ada juga kata dan angka yang tidak ada ("mengasuransi", "total Rp5.200.000").

## 6. Perubahan yang dicoba: target tanggapan tahap B ditetapkan

- **Alasan:** prioritas pertama adalah tahap B menanggapi argumen agen yang benar; dugaan saya, salah atribusi terjadi karena agen memilih sendiri dari tiga kutipan (contoh: angka SHINJI dikira milik ASUKA). Dugaan ini tidak terbukti oleh hasil di bawah.
- **Perubahan:** tiap agen diberi satu target (agen lain, dirotasi per siklus, tiap pendapat ditanggapi tepat sekali); blok tiga pendapat tetap identik; teks tugas B diperpendek. Tidak ada larangan baru.
- **Hasil:** tidak membaik.
  - target-b: bentuk tahap B rusak (label pendek) dan nama target sering tidak disebut. Dibaca langsung dari respons.
  - target-b2: lebih panjang, 4 terpotong (baseline 1 dan 2), dan **22** respons bicara sebagai pengguna (baseline 4 dan 13). Selisih 22 vs 4–13 melampaui derau yang terukur tapi ukuran sampel kecil; pembacaan manual mendukung arah yang sama.
  - Atribusi proxy tidak membaik (25/50 cocok vs 30/52 dan 29/51); "pengguna" orang ketiga turun (15 vs 47 dan 26) dan penyebutan nilai baru naik (40/50 vs 35/54 dan 38/54), tetapi yang pertama dalam rentang derau dan yang kedua hanya petunjuk.
- **Keputusan:** dibatalkan. Kode dikembalikan ke prompt baseline (hash `prompts.py` sama dengan baseline, dikonfirmasi). Varian diarsipkan di `eval/variants/target-assignment.md`.
- Catatan jujur: iterasi 2 adalah perbaikan teks dari perubahan yang sama (bukan perubahan baru); kedua hasil dilaporkan.

## 7. Yang dapat dan tidak dapat disimpulkan

Dapat:
- Alat evaluasi berfungsi dan dapat diulang; waktu siklus ≈ 10 dtk median di mesin ini (spesifikasi GPU tidak diverifikasi di sesi ini).
- Pada `qwen2.5:3b`, di kode saat ini: sekitar 1 dari 6 salah atribusi nyata di tahap B menurut pembacaan manual (3/18) dan 5/18 lain sebagian; suara-pengguna 4–13 dari ~105 respons; 1–2 dari 18 siklus berakhir terpotong.
- Penetapan target tahap B dengan dua teks yang dicoba tidak memperbaiki dan cenderung memperburuk identitas.

Tidak dapat:
- Menyatakan atribusi, fakta, atau identitas "andal". Tidak ada pengukuran yang menunjukkan perbaikan.
- Membandingkan selisih kecil antar-run: derau pada kode identik sebesar itu.
- Menggeneralisasi ke model lain, topik lain, atau percakapan lebih dari dua siklus.

## 8. Keterbatasan evaluasi

- Tiga kasus, dua siklus, tiga ulangan; satu model; satu penilai manual tidak buta; sampling tidak dikunci.
- Penilai otomatis proxy dan sudah direvisi di tengah pekerjaan (semua run dinilai ulang).
- Tidak ada interval kepercayaan; derau dilihat dari satu pasang run identik saja.
- Kepatuhan fakta (perbandingan angka, aritmetika) hanya dinilai lewat pembacaan; ini kemampuan model yang tidak tentu bisa diperbaiki lewat prompt.
- Hasil run disimpan di `eval/results/*.json` (berisi keluaran model untuk kasus fiktif; tidak ada data pribadi).

## 9. Kandidat langkah berikutnya (belum dikerjakan)

1. ~~Hapus "contoh pembuka" dari prompt sistem~~ (dikerjakan sebagai Eksperimen 1, §11; dibatalkan karena "Sebagai …" kembali).
2. Gandakan ulangan (≥10 per kasus) dan tentukan ambang dari derau terukur sebelum menyatakan efek.
3. Tandai penyalinan kata ganti pengguna ("pamanku") sebagai sasaran: satu perubahan terarah, bukan larangan baru.
4. Ukur dengan temperature/seed terkunci sebagai pembanding terkontrol (selain sampling bawaan yang dipakai aplikasi).
5. Pertimbangkan batas panjang B yang lebih rendah hanya jika terpotong tetap muncul pada evaluasi yang lebih besar.

## 10. Mengulang

```bash
cd ~/magi && source .venv/bin/activate
PYTHONPATH=src python3 eval/run_eval.py --label percobaan --reps 3    # butuh Ollama + qwen2.5:3b; ±4 menit
python3 eval/score.py eval/results/baseline.json eval/results/percobaan.json
PYTHONPATH=src:tests python3 -m unittest discover -s tests            # tes otomatis (tanpa model)
```

Baca respons aslinya di `eval/results/<label>.json`; jangan hanya mengandalkan tabel.

---

# 11. Eksperimen 1: hapus contoh pembuka (PRA-REGISTRASI, ditulis sebelum kandidat dijalankan)

Dibekukan di `eval/results/exp1_frozen.json` (hash scorer, kasus, runner, alat penilaian buta; hash prompt baseline).

**Perubahan tunggal:** hapus kurung `(contoh pembuka: "Aku condong ...", "Menurutku ...", atau langsung menyebut pilihan)` dari prompt sistem. Tidak ada pengganti. Model, alur diskusi, dan instruksi lain tidak berubah.

**Hipotesis sempit:** pembuka tahap A menjadi lebih beragam. Tidak ada hipotesis tentang atribusi, fakta, atau kemampuan debat.

**Desain:** baseline = salinan kode saat ini; kandidat = kode yang sama kecuali `prompts.py`. 3 ulangan per varian, 3 kasus, 2 siklus, sesi baru per kasus. Parameter sama dan tercatat (`num_ctx=4096`, `num_predict=220`, temperature/seed bawaan Ollama, versi Ollama, digest model). Urutan varian per ulangan diacak (seed tercatat) dan berselang-seling untuk mengurangi bias waktu.

**Metrik utama (otomatis, n=54 respons tahap A per varian):** bagian pembuka (2 kata pertama) yang paling sering muncul, dan jumlah pembuka unik.

**Pagar (tidak boleh terlihat memburuk):** siklus terpotong; suara-pengguna otomatis; manual buta: atribusi tahap B, penyalinan, fakta bermasalah pada topik `pengeluaran`; median waktu siklus.

**Kriteria mempertahankan perubahan (semua harus terpenuhi):**
1. Pembuka tahap A terbanyak: bagian kandidat ≤ bagian baseline − 20 poin persentase.
2. Siklus terpotong kandidat ≤ baseline + 1.
3. Suara-pengguna otomatis kandidat ≤ baseline + 6 respons.
4. Atribusi "benar" manual (dari respons B): bagian kandidat tidak lebih rendah dari baseline lebih dari 15 poin persentase.
5. Respons `pengeluaran` dengan masalah fakta (n/f/c, manual): kandidat ≤ baseline + 2.
6. Median waktu siklus kandidat ≤ 1,25× baseline.

**Cara melaporkan:** jumlah mentah dengan denominator. Hanya kriteria 1 yang memenuhi, dengan pagar aman → "perbaikan gaya terbatas"; tidak boleh diklaim sebagai kemampuan debat membaik. Selisih pada metrik lain yang kecil atau di dalam derau yang sudah terukur (§3) tidak disebut perbaikan. Uji Fisher hanya eksploratif (respons dalam satu siklus tidak independen; tanpa koreksi perbandingan ganda).

**Kegagalan penalaran angka dipisah dari kesalahan perilaku lain:** kode manual `n` (fakta benar disebut, hitungan/perbandingan salah) dilaporkan sendiri; kelompok kedua = suara pengguna, atribusi, penyalinan, bentuk. Penyebab kelompok kedua belum dipastikan (bisa prompt, bisa batas model); jangan dibaca sebagai bug prompt yang terbukti.

**Keterbatasan penilaian buta (diakui sebelum menilai):** penilai manual adalah AI yang sama dengan yang membuat perubahan. Label varian disamarkan dan blok diacak, tetapi pembuka "Aku condong" sendiri adalah petunjuk varian pada tahap A; penilaian atribusi (B), suara pengguna, dan fakta lebih sedikit terpengaruh namun tidak bebas dari bias.


## 11.1 Hasil Eksperimen 1

Kondisi: `qwen2.5:3b` digest `357c53fb659c`, Ollama 0.40.25, `num_ctx=4096`, `num_predict=220`, temperature/seed bawaan, 3 ulangan × 3 kasus × 2 siklus, urutan varian per ulangan acak (seed 20261222): ulangan 1 baseline lalu kandidat, ulangan 2 dan 3 kandidat lalu baseline. Hash scorer dan harness sama dengan berkas beku (diverifikasi). Baseline dan kandidat hanya berbeda di `prompts.py` (`2381fb4ef80e` vs `759585baadc8`; satu baris).

### Otomatis (scorer beku), angka mentah / denominator

| metrik | baseline | kandidat |
|---|---|---|
| respons | 108 | 106 |
| siklus selesai / respons terpotong | 18/18 / 0 | 17/18 / 1 |
| waktu siklus median (min–maks), dtk | 10,4 (8,2–14,2) | 10,1 (7,9–12,5) |
| **pembuka tahap A terbanyak** | "aku condong" **27/54** | "kamu ingin" **5/54** |
| pembuka tahap A unik (2 kata pertama) | 16/54 | 30/54 |
| **dibuka "Sebagai …"** | **0/108** | **7/106** (5× "Sebagai SHINJI", 2× "Sebagai AI") |
| bicara sebagai pengguna (proxy) | 8/108 | 11/106 |
| atribusi B proxy: cocok / tidak cocok / ambigu / tak menyebut | 26 / 23 / 5 / 0 dari 54 | 28 / 17 / 5 / 2 dari 52 |
| B menyalin agen lain / mengulang diri | 4 / 0 dari 54 | 1 / 3 dari 52 |
| kalimat persis dari agen lain | 5/108 | 4/106 |
| siklus 2 menyebut nilai baru / memakai nilai lama | 41/54 / 0/54 | 41/54 / 2/54 |
| respons dengan angka bukan dari pengguna (turunan ikut terhitung) | 5/108 | 17/106 |
| kata median / >100 kata | 52 / 0 | 50 / 1 |

### Manual, buta (satu penilai), angka mentah / denominator

| metrik | baseline | kandidat |
|---|---|---|
| suara pengguna (uv) | 10/108 | 14/106 |
| atribusi B: benar / sebagian / salah / tak menyebut | 31 / 9 / 14 / 0 dari 54 | 29 / 10 / 10 / 3 dari 52 |
| B menyalin agen lain tanpa alasan baru | 12/54 | 11/52 |
| `pengeluaran`: **kegagalan penalaran angka (n)** | 13/36 | 12/34 |
| `pengeluaran`: fakta pengguna dilanggar/dikarang (f) | 21/36 | 9/34 |
| `pengeluaran`: ada n, f, atau c | 25/36 | 19/34 |
| topik lain: fakta dilanggar/dikarang (f) | 6/72 | 9/72 |
| siklus 2: perubahan fakta salah dipakai (c) | 8/54 | 3/54 |

Tambahan pasca-hoc (tidak pra-registrasi, hitungan otomatis kasar): respons A yang menyebut agen lain padahal A tidak boleh melihatnya 4/54 vs 1/54; respons B yang membocorkan kata tugas ("Dukung dengan alasan baru:", "Kritik:" sebagai label) 2/54 vs 5/52.

Uji eksak Fisher, **eksploratif** (respons dalam satu siklus tidak independen, pola mengelompok per ulangan/agen, tanpa koreksi perbandingan ganda; jangan dibaca sebagai bukti): pembuka teratas p<0,001; "Sebagai" p=0,007; suara pengguna p=0,39; atribusi benar p=1,00; menyalin p=1,00; fakta pengeluaran n/f/c p=0,32; penalaran angka (n) p=1,00; f pengeluaran p=0,009; c siklus 2 p=0,20.

### Kriteria pra-registrasi

| # | kriteria | hasil |
|---|---|---|
| 1 | bagian pembuka teratas turun ≥ 20 poin | terpenuhi: 50,0% → 9,3% (turun 40,7 poin) |
| 2 | terpotong ≤ baseline + 1 | terpenuhi: 1 vs 0 |
| 3 | suara pengguna otomatis ≤ baseline + 6 | terpenuhi: 11 vs 8 |
| 4 | atribusi benar tidak turun > 15 poin | terpenuhi: 55,8% vs 57,4% |
| 5 | pengeluaran n/f/c ≤ baseline + 2 | terpenuhi: 19 vs 25 |
| 6 | median waktu ≤ 1,25× | terpenuhi: 10,1 vs 10,4 dtk |

### Keputusan: perubahan TIDAK dipertahankan

- Keenam kriteria tertulis terpenuhi secara mekanis, dan metrik utama membaik jelas: **perbaikan gaya terbatas** (pembuka lebih beragam).
- Namun **pembukaan "Sebagai …" kembali** (0/108 → 7/106), yaitu bentuk kebocoran identitas yang dikeluhkan di sesi sebelumnya. Pola mengelompok (SHINJI di topik `pengeluaran`, dua ulangan; REI "Sebagai AI" di `proyek`), sehingga p=0,007 melebih-lebihkan, tetapi arahnya jelas.
- **Celah pra-registrasi (kesalahan saya):** "Sebagai" tidak saya masukkan sebagai pagar. Syarat dari permintaan ("tidak terlihat memperburuk perilaku penting") lebih menentukan daripada daftar tertulis, jadi perubahan dibatalkan. Prompt kembali ke baseline (`prompts.py` `2381fb4ef80e`, dikonfirmasi). Varian diarsipkan di `eval/variants/no-example-opener.md`.
- Dugaan yang **tidak terbukti**: contoh pembuka mungkin ikut "menahan" model dari memakai "Sebagai X". Konsisten dengan data (pada 5 run dengan contoh: 0 "Sebagai" di empat run dan 2 di `target-b2`; pada satu run tanpa contoh: 7), tetapi satu eksperimen tidak membuktikan mekanisme.
- Tidak ada eksperimen prompt lanjutan yang dijalankan.

### Bukti: yang TIDAK boleh diklaim

- Debat/atribusi/fakta tidak terbukti membaik: tidak ada selisih bermakna pada atribusi (31/54 vs 29/52), penyalinan (12/54 vs 11/52), suara pengguna (10/108 vs 14/106), atau penalaran angka (13/36 vs 12/34).
- Selisih "f pengeluaran" 21/36 vs 9/34 dan "c" 8/54 vs 3/54 tidak diklaim sebagai perbaikan: tidak pra-registrasi, eksploratif, mengelompok, dan arahnya tidak diprediksi. Penilai adalah AI yang sama dengan pengembang, satu orang, dan pembuka tahap A membocorkan identitas varian, jadi blind tidak penuh.

### Kegagalan penalaran angka vs masalah perilaku lain (dipisah; penyebab kelompok kedua belum dipastikan)

- **Penalaran angka (model, tidak berubah oleh prompt: 13/36 vs 12/34):** fakta dibaca benar tetapi perhitungan atau perbandingannya salah. Contoh respons asli: "biaya perbaikan Rp2.000.000 … melebihi tabungan Rp3.000.000"; "biaya perbaikan … jauh di atas batas beli baru Rp7.000.000"; "menabung tambahan Rp700.000 … untuk membeli laptop baru" (kekurangannya Rp4.000.000); "memperbaiki … 1.200.000 … mengakibatkan utang" padahal tabungan Rp3.000.000; "tabungan bulanan Rp5.500.000"; 3×2 jam + 2 jam dalam 6 jam. Tampaknya batas kemampuan `qwen2.5:3b`; belum ada bukti prompt bisa memperbaikinya.
- **Masalah perilaku (penyebab belum dipastikan; bisa dipengaruhi prompt, bisa batas model, bukan bug prompt yang terbukti):** suara pengguna ("pamanku", "Aku mahasiswa", "Aku sudah bisa Python"), atribusi salah/sebagian (23 dari 54 dan 20 dari 52 tidak sepenuhnya benar), penyalinan kalimat agen lain, kebocoran kata tugas, "Sebagai …", fakta dikarang ("tabungan bulanan", "Rp1.500.000" milik agen lain, "dana darurat belum terpenuhi").

## 12. Known issues (kode saat ini = baseline; angka dari eksperimen ini kecuali disebut)

1. **Atribusi tahap B:** 14/54 salah dan 9/54 sebagian (manual, baseline); argumen/angka milik agen lain atau dikarang.
2. **Suara pengguna:** 8–10 dari 108 respons (otomatis/manual), 4–13 pada run sebelumnya; kalimat pengguna disalin tanpa mengganti kata ganti.
3. **Penalaran angka pada topik pengeluaran:** ±1/3 respons (13/36) memuat perhitungan/perbandingan yang salah.
4. **Fakta dikarang atau dilanggar:** ±1/2 respons pengeluaran pada baseline (21/36, ditandai eksploratif karena varian berbeda jauh), termasuk menyarankan berutang padahal pengguna menolak utang.
5. **Perubahan fakta di siklus 2 salah dipakai:** 8/54 (nilai lama, arah terbalik, atau perubahan diperlakukan sebagai hipotesis).
6. **Penyalinan antar agen:** 12/54 respons B menyalin kalimat agen lain tanpa alasan baru.
7. **Pembuka seragam ("Aku condong" 27/54):** diketahui penyebabnya, tidak diperbaiki karena menghapusnya membawa "Sebagai …" kembali.
8. **Respons terpotong:** 0–2 dari 18 siklus per run (kode identik); siklus berhenti terkendali.
9. **Kebocoran kata tugas** di B ("Dukung dengan alasan baru:", "Kritik:"): 2–5 dari ±53 B.
10. **Tahap A merujuk agen lain** padahal tidak boleh melihatnya: 1–4 dari 54 (kasar).
11. Tetap berlaku dari §7–§8: satu model, sampel kecil, satu penilai, belum diuji di Windows, derau antar-run besar.


## 13. GUI v0.3 (prototipe eksperimental): verifikasi, dilaporkan terpisah

Konteks: v0.2 **tetap belum stabil**. Atribusi dan suara pengguna (§12) adalah masalah perilaku yang penyebabnya belum dipastikan, bukan bug prompt yang terbukti; GUI hanya menampilkannya apa adanya (tanpa mengganti teks keluaran, tanpa skor keyakinan/konsensus/telemetri). Prompt tidak diubah (hash `prompts.py` tetap `2381fb4ef80e`); tidak ada eksperimen prompt atau penggantian model.

### 13.1 Tes otomatis
118 tes Python lulus (75 sebelumnya + 43 baru), termasuk 5 tes node untuk reducer (dijalankan oleh satu tes Python). Uji mutasi pada dua jalur penting (pemetaan pembatalan → `stopped`, penolakan siklus kedua) membuat tes gagal seperti seharusnya. Satu bug nyata ditemukan tes: `OllamaClient.abort_active()` tidak memutus koneksi pada server `Connection: close` karena `http.client` melepas `conn.sock`; sudah diperbaiki (socket disimpan sendiri). Tes ini memakai server HTTP/1.0 tiruan; pada Ollama sungguhan jalur ini diuji di §13.3.

### 13.2 Verifikasi visual/browser (Chrome 153 headless, CDP, Ollama tiruan)
Dijalankan dua kali (setelah perbaikan pertama). Temuan yang diperbaiki: strip banner kosong (atribut `hidden` kalah oleh `display:flex`), label EKSPERIMENTAL sulit dibaca, kolom "Tahap" terlalu tinggi, `favicon` 404, dan `step` pada kolom pengaturan yang membuat nilai 220 tidak valid bagi browser (tombol Simpan diam-diam gagal). Hasil akhir: tanpa galat JS (satu 400 sengaja saat menguji penolakan endpoint non-localhost), reload di tengah siklus menyambung kembali ke tahap B, Berhenti menampilkan status DIHENTIKAN dengan teks parsial berlabel "terputus (tidak disimpan)", sesi baru/lanjut/riwayat bekerja, tidak ada luapan horizontal pada 390 px dan 820 px, teks `<b>tebal</b>` dan `[SHINJI]` tampil harfiah. Tangkapan layar diperiksa manual (desktop, seluler, laci TERMINAL DOGMA, dialog). Belum: Firefox, Safari, Windows, pembaca layar, audit aksesibilitas penuh, uji kontras formal.

### 13.3 Inference nyata (`qwen2.5:3b`, Ollama 0.40.25, database/konfigurasi di direktori sementara)
- Satu siklus lengkap lewat GUI: `completed`, 16,2 dtk, 595 kejadian token; teks stream identik dengan teks tersimpan pada keenam respons.
- Berhenti setelah 9 token pada stream nyata: status `stopped` 0,03 dtk setelah permintaan; tidak ada respons tersimpan; kontrol kembali.
- Reload di tengah siklus: server melaporkan siklus aktif; replay dari awal memuat awalan kejadian yang sama; siklus selesai `completed`.
- Basis data akhir: siklus `completed`, `stopped`, `completed`; 12 respons `complete`, 0 `truncated`.
- Satu siklus `magi chat` nyata `completed` (6 respons `complete`).
- Bukan penilaian kualitas: contoh keluaran yang terlihat masih memuat masalah di §12 (mis. "pengguna" orang ketiga, atribusi yang meragukan). Kecepatan GPU tidak diukur.

> Catatan: tampilan yang diverifikasi di §13.2 (formasi panel berisi paragraf, latar pola) sudah **diganti** oleh redesain di §14; fungsi (satu siklus aktif, Berhenti, replay, sesi) tidak berubah.

### 13.4 Keterbatasan GUI
Satu server = satu keadaan bersama untuk semua tab; token ada di terminal/proses; teks parsial tidak tersimpan; replay hanya selama server hidup; polling (bukan SSE) sehingga ada banyak permintaan kecil saat streaming; formasi untuk nama persona selain REI/SHINJI/ASUKA memakai slot cadangan.


## 14. Redesain GUI v0.3 (keterbacaan): verifikasi, dilaporkan terpisah

Konteks: v0.2 tetap **belum stabil**; GUI tetap **prototipe eksperimental**. Redesain hanya mengganti lapisan statis (`index.html`, `app.css`, `app.js`, `reducer.js` diperluas dengan urutan agen). Backend (`Discussion`, `Observer`, `Store`, `AppCore`, server HTTP), database, CLI, launcher, prompt, dan model **tidak diubah**. Masalah perilaku agen (atribusi, suara pengguna, fakta, hitungan) tidak diperbaiki oleh redesain dan penyebabnya belum dipastikan.

### 14.1 Perubahan yang diukur
Latar pola belah ketupat dan header agen berwarna besar dihapus. Formasi segitiga yang memuat paragraf diganti diagram tiga unit kecil (nama + status) di bar CENTRAL DOGMA; jawaban agen kini satu alur vertikal (Pendapat awal → Tanggapan, berurutan sesuai giliran). Sidebar TERMINAL DOGMA 232 px, bisa diciutkan dan digulir; penjelasan teknis dan path database pindah ke Pengaturan, penjelasan keterbatasan panjang pindah ke Bantuan. Composer selalu terlihat; Enter kirim, Shift+Enter baris baru.

### 14.2 Tes otomatis
124 tes Python lulus (118 sebelumnya; +6 tes kontras/dekorasi/tipografi yang membaca `app.css`; tes statis disesuaikan dengan label baru) dan 6 tes node untuk reducer (urutan agen per tahap ditambah). Tidak ada backend yang berubah, sehingga tes backend tidak diubah.

### 14.3 Browser (Chrome 153 headless, emulasi; data mock)
77 dari 77 pemeriksaan lulus pada run terakhir; tanpa galat/peringatan konsol. Angka terukur utama:

| hal | hasil |
|---|---|
| 1366×768: header / bar CENTRAL DOGMA / diagram | 58 px / 105 px / 84 px (diagram 10,9% tinggi layar; header + CENTRAL DOGMA 21,2%) |
| 1366×768: area percakapan | 512 px (66,7% tinggi layar); sidebar 232 px; composer terlihat penuh (675–768 px) tanpa gulir halaman |
| lebar baris | `70ch` ≈ 80 karakter rata-rata; 16 px; line-height 1,60 |
| streaming (±50 token/dtk dari server tiruan) | riwayat lama: 0 mutasi DOM; pembaruan teks aktif ±4 kali/dtk (batas 150 ms); posisi composer/header/bar konstan (1 nilai unik pada 8 sampel) |
| autoscroll | jarak ke dasar maks 0 px saat di dasar; saat membaca ke atas posisi tidak berubah selama 2,5 dtk streaming (6245 → 6245) dan tombol "Pesan baru" muncul/berfungsi; halaman (window) tidak bergulir |
| fokus input | tetap pada textarea dengan draf utuh selama update status; setelah Berhenti fokus kembali ke textarea |
| reload di tengah siklus | menyambung kembali (BERJALAN, teks dipulihkan lewat replay); panggilan inference sebelum/sesudah reload: 6 → 6 (tanpa duplikat); satu entri pesan pengguna |
| Enter ganda saat siklus berjalan | ditolak dengan petunjuk; total panggilan ≤ 6 (satu siklus) |
| error / terpotong / dihentikan / terinterupsi | tampil apa adanya dengan label dan ikon ("✕ GAGAL", "■ DIHENTIKAN", "⚠ TERINTERUPSI", "⚠ terpotong (bukan pendapat lengkap)"); parsial ditandai "terputus (tidak disimpan)"; karakter `<b>` dan `[SHINJI]` tampil harfiah |
| seluler 390×844 | tanpa gulir horizontal dan halaman tidak bergulir; diagram jadi chip (37 px, 4,4%); percakapan 550 px; composer terlihat; target sentuh ≥ 44 px (badge 36 px); drawer: fokus ke "+ Sesi baru", Escape menutup dan fokus kembali ke pemicu; keyboard virtual disimulasikan dengan tinggi 470 px: input tetap terlihat |
| zoom 200% (683×384 CSS px, dsf 2) | tanpa gulir horizontal, halaman tidak bergulir, header satu baris 54 px, area percakapan 210 px, input terjangkau |
| zoom 400% (341×192) | tanpa gulir horizontal; input terjangkau lewat gulir halaman (area percakapan praktis tidak tersisa; layar sekecil itu hanya dijamin tidak ada konten hilang) |
| keyboard | urutan Tab melewati skip-link, badge, Model, Pengaturan, Bantuan, Ciutkan, Sesi baru, daftar sesi; cincin fokus 3 px pada semua yang dicoba; Enter membuka dialog, Escape menutup dan mengembalikan fokus ke pemicu; Shift+Enter menyisipkan baris baru dan tidak mengirim; sidebar bisa diciutkan/dibuka dengan keyboard |

### 14.4 Kontras (WCAG 2.x)
Dikunci oleh `tests/test_gui_contrast.py` (dari CSS) dan diukur ulang di DOM. Teks normal terendah 7,52:1 (status unit pada `surface2`); isi respons 16,4:1; nama agen REI 10,4 / SHINJI 10,5 / ASUKA 9,4; teks galat pada latar galat 7,0:1; teks tombol utama pada amber 10,2:1. Batas kontrol `#74857F`: 4,93 (di `bg`), 4,46 (di `surface`), 4,00 (di `surface2`), semuanya ≥ 3:1. Warna galat dan ASUKA memang berdekatan; keduanya dibedakan dengan label/ikon dan komponen yang berbeda (catatan galat berlatar merah gelap dengan "✕ GAGAL"; warna ASUKA hanya pada penanda kecil dan nama), bukan hanya warna.

### 14.5 Model nyata
GUI hasil redesain, `qwen2.5:3b` lewat Ollama 0.40.25, database/konfigurasi sementara: satu siklus `SELESAI` dalam 16,1 dtk, 6/6 respons berstatus selesai (42–72 kata), posisi tetap di dasar, composer terlihat, tanpa gulir horizontal, tanpa galat konsol. Bukan penilaian kualitas persona; isi jawaban tetap memuat masalah di §12.

### 14.6 Temuan selama verifikasi (sudah diperbaiki)
`#srStatus` (live region) menambah 1 px tinggi gulir halaman sehingga scrollbar halaman muncul; scrollbar bawaan berwarna terang (kini `color-scheme: dark` + `scrollbar-color`); kolom diagram melebar mengikuti isi dan memotong teks status unit; header membungkus dua baris pada 683 px (teks koneksi disembunyikan secara visual ≤ 780 px, tetap terbaca pembaca layar); textarea awal dua baris boros tinggi (kini satu baris dan tumbuh sampai 168 px). Kegagalan yang muncul saat verifikasi ternyata berasal dari alat uji (server tiruan yang tidak dimatikan, tag `[SLOW]` yang terbawa riwayat), bukan dari aplikasi; skrip dan server tiruan diperbaiki.

### 14.7 Keterbatasan verifikasi
Hanya Chrome headless di Linux. Seluler dan zoom adalah emulasi ukuran viewport, bukan perangkat sentuh, keyboard virtual, atau zoom browser sungguhan. Tidak diuji dengan pembaca layar atau di Firefox/Safari/Windows; tidak ada audit aksesibilitas formal. "Nyaman dibaca" adalah penilaian saya atas tangkapan layar dan angka (lebar baris, ukuran, kontras), bukan uji pengguna. Data percakapan panjang berasal dari server tiruan (kalimat berulang), jadi kesan isi tidak mewakili model sungguhan. Jalur Tab melewati seluruh daftar sesi sebelum mencapai composer (skip-link tersedia); daftar sesi tidak memakai navigasi panah.


## 15. v0.4.0a1: jawaban akhir, ingatan, dan perbaikan kualitas terbatas

Bagian ini memisahkan empat hal yang tidak boleh dicampur: **(a)** keberhasilan implementasi (tes mock), **(b)** kualitas jawaban model asli, **(c)** pemeriksaan browser, **(d)** pengukuran kinerja. Tes yang lulus tidak membuktikan model patuh; satu bacaan manual tidak mewakili populasi.

### 15.1 Kondisi dan metode

- Model `qwen2.5:3b` (digest `357c53fb659c`), Ollama 0.40.25, `num_ctx=4096`, `num_predict=220`, suhu bawaan Ollama (tidak diatur), RTX 4050 6 GB. Setiap kasus memakai sesi baru; hanya `messages` dikirim ke agen.
- **Delapan kasus** (`eval/cases_v04.json`, 2 siklus tiap kasus): tiga kasus v0.2 yang sama (`proyek`, `waktu`, `pengeluaran`) dan lima kasus baru yang ditulis sebelum melihat keluaran apa pun: curhat nilai ujian 70, pertanyaan fakta/hitungan, keputusan dengan angka (dua tawaran kerja), ide/proyek dengan perubahan fakta, dan pengeluaran dengan dana wajib dan syarat **tanpa utang**. Tiga ulangan per kasus untuk baseline dan kandidat (144 respons per lari + siklus gagal).
- **Penilai dibekukan sebelum membandingkan** (`eval/score.py` dari v0.2 + `eval/score_v04.py`; hash tercatat di berkas hasil). Metrik otomatis adalah proksi kasar. Pembacaan manual dilaporkan terpisah dan dinyatakan sebagai pembacaan manual.
- Hash `prompts.py`: baseline `2381fb4ef80e`; Kandidat 1 `0d6fd0a98974`; Kandidat 2 / bentuk akhir tahap A-B `9faff1497cb8`; sintesis v2 `26296db2f08a`.
- Batas yang saya tetapkan: **dua kandidat perubahan kualitas**. Keduanya terpakai. Kalkulator tidak dievaluasi terhadap model (lihat 15.4).

### 15.2 Baseline v0.4 (kode v0.3 apa adanya, enam panggilan)

283 respons dari 43 siklus selesai dari 48 (5 siklus gagal karena respons terpotong). Waktu siklus median 9,9 dtk (maks 13,0). Hitungan otomatis (proksi; penyebut di tiap sel):

| metrik | baseline | Kandidat 1 | Kandidat 2 |
|---|---|---|---|
| respons terpotong / siklus selesai | 5 / 43 dari 48 | 1 / 47 dari 48 | 2 / 46 dari 48 |
| pembuka "Sebagai" / label `[NAMA]` | 1/283 / 0 | 1/288 / 2 | 0/284 / 0 |
| suara pengguna (proksi) | 18/283 | 29/288 | 38/284 |
| menyebut "pengguna" (orang ketiga) | 126/283 | 84/288 | 140/284 |
| atribusi tahap B tidak cocok (proksi) | 46/139 | 46/144 | 30/140 |
| menyalin agen lain / mengulang diri | 5 / 2 dari 139 | 12 / 4 dari 144 | 7 / 3 dari 140 |
| siklus 2 memakai nilai lama (proksi) | 5/143 | 13/144 | 11/144 |
| saran utang pada kasus tanpa-utang | 8/70 | 16/72 | 12/72 |
| persamaan eksplisit yang salah | 0/18 | 0/27 | 0/7 |
| **format debat bocor pada curhat** | **14/36** | **0/36** | **0/36** |

### 15.3 Dua kandidat dan apa yang diputuskan

**Audit permintaan (tanpa perubahan):** setiap permintaan tepat `[system(satu persona), user(...)]`, `messages` dibuat baru, pendapat agen lain berupa data `<kutipan ...>`, blok tahap B identik untuk semua agen, tidak ada contoh pembuka (sudah dikunci tes v0.2). Tidak ditemukan pencampuran pesan atau mutasi bersama. Penyebab masalah atribusi/suara pengguna karena itu **belum dapat dikaitkan ke konstruksi permintaan**; tampaknya perilaku model.

**Temuan akar yang jelas dari baca contoh:** tugas tahap A memaksa "(3) satu syarat spesifik yang akan mengubah posisimu" dan tahap B memaksa kritik/dukung/revisi. Pada pesan curhat ini menghasilkan respons seperti "Syarat spesifik yang akan mengubah posisiku adalah jika kamu berbagi lebih banyak…" dan "nilai 70 sudah tinggi" (menilai kering perasaan yang sedih).

**Kandidat 1:** petunjuk tugas khusus menurut jenis pesan (klasifikasi kata kunci deterministik, tanpa panggilan model) untuk curhat, fakta, keputusan, dan ide. Hasil:
- Curhat: format debat 14/36 → 0/36.
- Fakta/keputusan/ide: tidak ada metrik yang membaik secara andal; ada kenaikan (saran utang 8 → 16 per 70-72, nilai lama 5 → 13, penyalinan 5 → 12) yang sebagian derau, sebagian tidak bisa dibedakan dari efek. Kenaikan "nilai terbukti benar" pada kasus fakta (25 → 35 dari 36) **ternyata artefak penilai**: pola kebenaran siklus 2 memuat kata "cukup" yang juga cocok dengan "belum cukup". Dihitung ulang dengan aturan regex yang memisahkan keduanya (sampelnya dibaca manual): jawaban siklus 2 yang salah ("belum cukup" padahal Rp770.000 ≥ Rp700.000) 14/18 pada baseline dan 18/18 pada Kandidat 1; aturan itu kasar, jadi ini petunjuk bahwa tidak ada perbaikan, bukan pengukuran presisi.
- Sebutan "pengguna" turun 126 → 84, tetapi kembali 140 pada Kandidat 2 (yang tidak memuat teks tugas baru untuk kasus non-curhat), jadi penurunan itu berasal dari varian yang dibuang; menarik sebagai petunjuk (kata "pengguna" di teks tugas tampak memancing kata itu), **belum diuji**.

**Kandidat 2 (diputuskan sebelum dijalankan):** hanya varian curhat dipertahankan (tahap A dan B); semua jenis lain dikembalikan, dan diverifikasi sama persis dengan baseline karakter per karakter. Ini sekaligus memberi **replikasi prompt identik** untuk ukuran derau. Hasil: format debat pada curhat tetap 0/36.

**Derau (penting):** pada kasus dengan prompt identik antara baseline dan Kandidat 2, metrik yang sama berbeda besar: suara pengguna kasus `proyek` 3 vs 17 dari 36; respons terpotong 5 vs 2; total sebutan "pengguna" 126 vs 140. Karena itu **selisih sebesar itu pada kasus lain tidak dihitung sebagai perbaikan atau kemunduran**.

**Pembacaan manual curhat (tahap B, 18 respons per lari; satu pembaca, bukan buta):**
- Format debat hilang dan tahap A menanggapi perasaan ("Aku mengerti kecewa kamu…") tanpa "syarat/posisi".
- **Kompensasi buruk:** pada tahap B, perasaan pengguna sering dialamatkan ke agen lain atau dikatakan milik agen lain ("Aku mengerti perasaan sedihmu, ASUKA", "SHINJI mengatakan perasaannya sedih dan ujiannya cuma 70"), ada suara pengguna ("temanku mendapatkan 90") dan satu nama karangan ("Rini"). Dengan satu aturan regex untuk semua lari: baseline 1/18, Kandidat 1 2/18, Kandidat 2 11/18. Kandidat 1 dan 2 memakai teks curhat yang identik, jadi 2 vs 11 adalah derau antar-lari; digabung 13/36 vs 1/18 (uji eksak Fisher dua sisi p = 0,02). **Jangan mempercayai p-value ini:** uji itu mengasumsikan respons saling bebas, padahal respons dalam satu siklus saling bergantung, dan dua lari dengan prompt identik (2/18 vs 11/18) juga "signifikan" (p = 0,0045). Dibaca sebagai petunjuk arah yang kuat, bukan bukti kuantitatif. Baseline sendiri memaksakan format debat pada curhat, jadi bukan "lebih baik", hanya gagal dengan cara lain.
- Keputusan: **Kandidat 2 dikirim** karena menghapus kegagalan yang secara khusus dilaporkan (format debat pada curhat) di dua lari terpisah, dengan kompensasi yang diumumkan di sini dan di README. Eksperimen berikutnya yang jelas: kembalikan hanya `_B_CURHAT` ke bentuk lama dan pertahankan `_A_CURHAT` (belum dijalankan; batas dua kandidat sudah terpakai).

### 15.4 Status masalah v0.2

| Masalah | Bukti | Status |
|---|---|---|
| Identitas tertukar ("Sebagai X", label `[NAMA]`) | 1/283 → 0/284; 0 label | tidak tampak pada 8 kasus; tidak ada klaim perubahan |
| Berbicara sebagai pengguna | proksi 18 → 29 → 38 dari ~285; derau 3 vs 17 pada prompt identik; jawaban akhir v1 2/30, v2 0/29 | **Masih terbuka** |
| Salah atribusi tahap B | proksi 46/139 → 46/144 → 30/140 (derau); curhat tahap B memburuk (lihat 15.3) | **Masih terbuka** (curhat B lebih buruk) |
| Menyalin tanpa alasan baru | 5+2 → 12+4 → 7+3 dari ~140 | **Masih terbuka** |
| Fakta/kendala dikarang atau dilanggar, nilai lama dipakai | nilai lama 5 → 13 → 11 dari ~144; saran utang 8/70 → 16/72 → 12/72; jawaban akhir menyebut "beban hutang" pada kasus tanpa-utang | **Masih terbuka** |
| Hitungan/perbandingan salah | persamaan eksplisit jarang ditulis (0/18, 0/27, 0/7), jadi proksi tidak sensitif; manual: kos Rp700.000 vs sisa Rp770.000 dijawab salah 14/18 (baseline), 18/18 (K1); jawaban akhir ikut salah ("surplus Rp1.000.000" seharusnya Rp800.000) | **Masih terbuka**; kalkulator ada sebagai modul teruji tetapi **tidak dievaluasi terhadap model** dan **mati secara bawaan** |
| Format debat dipaksakan pada pesan emosional | 14/36 → 0/36 → 0/36 (tahap A dan B), dikonfirmasi bacaan manual | **Diperbaiki dengan bukti** (hanya format), dengan kompensasi atribusi |
| Terpotong | respons 5/283 → 1/288 → 2/284; siklus gagal 5/48 → 1/48 → 2/48; prompt hampir identik di dua lari terakhir, jadi selisihnya derau | **Tidak ada klaim perbaikan**; batas keluaran tahap C dinaikkan karena terbukti mepet (15.5) |

Penilai tetap beku sehingga membawa cacatnya: pola kebenaran fakta siklus 2 ("cukup" juga cocok "belum cukup"), dan pola suara pengguna pada curhat yang juga cocok dengan empati sah ("Aku sedih mendengar…"; dari 10 contoh yang dibaca, sebagian besar adalah empati, bukan suara pengguna). Angka-angka itu dilaporkan, bukan diklaim sebagai ukuran yang tepat.

### 15.5 Jawaban akhir (tahap C)

Mekanisme: lihat README dan §15.7. **Kualitas** (pembacaan manual 16 jawaban akhir v1, lalu penilai beku pada v1 dan v2):

Contoh nyata kegagalan v1 (model 3B): pembuka meta "Berikut adalah jawaban akhir MAGI untuk pengguna:", "Saya setuju dengan pendapat ASUKA dan SHINJI" (berperan sebagai peserta), "waktuku yang hanya 4 jam… Rekomendasiku" (berbicara sebagai pengguna), "Semoga berhasil, pengguna!", salah hitung ("surplus Rp1.000.000" padahal Rp800.000), "beban hutang" pada kasus tanpa utang, "gaji tawaran B lebih tinggi" padahal A Rp6 juta, dan jawaban curhat 2 yang mengabaikan perasaan "minder".

Aturan keputusan dibekukan **sebelum** v2 dijalankan: v2 dipertahankan bila jumlah gabungan (pembuka meta + "pengguna" + "Anda" + suara persona + suara pengguna) turun >= 25% **dan** jumlah siklus gagal/terpotong tidak naik.

| (n jawaban akhir selesai) | v1 (2 lari, 30) | v2 (2 lari, 29) |
|---|---|---|
| pembuka meta | 15/30 | 3/29 |
| menyebut "pengguna" | 21/30 | 14/29 |
| memakai "Anda" | 9/30 | 3/29 |
| suara persona | 8/30 | 3/29 |
| suara pengguna | 2/30 | 0/29 |
| **gabungan** | **55** | **23** (-58%) |
| siklus gagal / jawaban akhir terpotong | 2 / 0 | 1 / 2 |
| saran utang (kasus tanpa-utang) | 1/6 | 3/7 |
| kata median | 105 | 113 |

**Aturan tidak terpenuhi sepenuhnya:** syarat kedua gagal (siklus gagal total 2 → 3, karena 2 jawaban terpotong pada batas 440 token). Penyebabnya teknis dan terlihat: dua jawaban itu adalah daftar ±204-228 kata dan batas 440 token ≈ 200 kata; jawaban v1 terpanjang 198 kata (persentil ke-90: 177), jadi v1 hanya beruntung. **Ini penyimpangan saya dari aturan yang saya tulis sendiri**, bukan kelulusan aturan: saya memilih v2 dan menaikkan batas keluaran tahap C dari 2x menjadi 3x `num_predict` (660 token). Konfigurasi akhir ini diukur dalam satu lari konfirmasi:

| konfigurasi akhir (v2 + 660 token; 1 ulangan × 8 kasus = 16 siklus) | hasil |
|---|---|
| siklus selesai / gagal | 14 / 2 (keduanya karena respons persona tahap B terpotong; bukan tahap C) |
| jawaban akhir terpotong | **0/14** |
| pembuka meta / "pengguna" / "Anda" / suara persona / suara pengguna | 2 / 5 / 1 / 1 / 1 dari 14 |
| gabungan cacat per jawaban | 0,71 (v1 1,83; v2 0,79) |
| kata median (maks) | 139 (272, sebuah daftar bernomor) |
| waktu siklus median (maks) | 13,9 dtk (16,3) |

Hanya 14 jawaban: ini konfirmasi bahwa batas 660 token menghentikan pemotongan, **bukan** bukti kualitas. Cacat yang masih terbaca pada konfigurasi akhir: "Berikut adalah jawaban akhir dari saya…" (kasus `proyek` siklus 2), "Selamat pagi, teman." pada curhat, "aku akan mengambil langkah-langkah…" dan "kami menyarankan" (peran ganda), "Kamu, pengguna, memiliki…", hitungan salah ("dana pokok Rp700.000 yang kamu miliki" pada kasus tanpa-utang), dan jawaban `waktu` 272 kata yang berupa daftar panjang. Jawaban untuk curhat siklus 1 langsung memberi daftar langkah belajar (bertentangan dengan arahan "tanpa daftar tugas"), jadi arahan di prompt sintesis tidak dipatuhi andal oleh model 3B.

Saran utang 1/6 → 3/7 (tiga contoh, bukan perbedaan yang bisa dipercaya) dan jawaban tetap sering salah hitung; **jawaban akhir tidak memperbaiki kesalahan agen**, kadang menggandakannya. Jangan membaca jawaban MAGI sebagai verifikasi.

### 15.6 Ingatan dengan model asli (prompt sungguhan di database sementara, data fiktif)

`eval/real_memory_check.py` merekam payload nyata (`payload_sink`) dan memeriksa isinya. Semua 11 pemeriksaan lulus (`eval/results/v04-memory-real.json`): fakta bersama ada di prompt ketiga agen; catatan pribadi REI hanya di prompt REI dan tidak di prompt agen lain maupun sintesis; fakta yang diedit (Rp3.000.000 → Rp4.000.000) muncul sebagai nilai baru dan nilai lama tidak ada di blok ingatan; pesan terbaru (ralat) utuh di semua prompt; di sesi baru ingatan lintas-sesi ikut dan ingatan sesi lain serta catatan pribadi sesi lain **tidak**; "tidak berutang" tidak dikirim saat pesan tidak relevan; posisi otomatis hanya dari respons B lengkap, satu aktif per agen per sesi; tidak ada fakta pengguna dibuat otomatis.

Skrip mengulang skenario di sesi baru bila model memotong respons (maks. 3 percobaan, dicatat); pada lari akhir semua skenario lulus pada percobaan pertama. Pada lari sebelumnya skrip yang sama gagal satu pemeriksaan karena respons SHINJI tahap B terpotong sehingga tidak ada tahap C; itu perilaku model, dan alasan skrip kini mengulang.

**Ini bukti konstruksi prompt, bukan bukti model memakai ingatan dengan benar.** Keluaran lari akhir: nilai baru dari ingatan dipakai (S1b: gaji Rp4.000.000 dan kos Rp700.000 muncul di jawaban), tetapi penalarannya tetap salah. S1: setelah kos Rp1.000.000 dan makan Rp1.200.000 agen menyebut "masih memiliki Rp1.600.000" (transport Rp300.000 diabaikan; sisa sebenarnya Rp500.000) lalu jawaban akhir menyimpulkan cukup membeli headphone Rp800.000 tanpa berutang, yaitu kesimpulan yang salah. S1b: "sisa keuanganmu masih Rp2.100.000" sekaligus "masih melebihi anggaran" (kontradiktif). S2: fakta "6 jam per minggu" dipakai di respons dan jawaban akhir; "tidak mau berutang" tidak dikirim karena tidak relevan dengan pesannya.

### 15.7 Mekanisme (tes mock) dan kompatibilitas

- 187 tes Python + 8 tes node lulus, tanpa GPU. Mencakup: urutan tujuh panggilan sekuensial; tidak ada tahap C setelah kegagalan tahap A/B, respons terpotong, pembatalan, stream terputus; kegagalan dan pemotongan tahap C menjaga enam respons; reload tidak menggandakan jawaban akhir; sesi lama tanpa sintesis dan tidak disintesis saat dilanjutkan; isolasi pesan dan identitas; kepemilikan dan lingkup ingatan; catatan agen lain tidak masuk prompt (termasuk uji mutasi yang membuktikan tes ini gagal bila filter pemilik dilonggarkan); edit/nonaktifkan/hapus mempengaruhi seleksi berikutnya; fakta baru diprioritaskan; anggaran tidak memotong pesan terbaru; isi ingatan berisi instruksi diperlakukan sebagai data; kalkulator (rupiah, desimal, biaya, tabungan, dana wajib, satuan tak cocok, input ambigu dan bermusuhan); presedensi konfigurasi; pemakaian ulang instans (token salah, pid basi, layanan lain di port itu); peluncur; konsistensi versi.
- **Migrasi:** skema v0.3 (tanpa kolom `status`, tanpa tabel baru) dibuka dua kali tanpa kehilangan data; tiga salinan database nyata (`magi.db` pengguna, dua database uji) dibuka dua kali: jumlah sesi, siklus, dan respons tidak berubah (2/2/12, 1/1/6, 3/2/8), tabel baru kosong, tidak ada sintesis otomatis, `has_synth=0` untuk siklus lama, dan hash berkas asli tidak berubah. Paket yang dibangun dari salinan sementara memuat semua modul, berkas statis, titik masuk, dan versi 0.4.0a1.
- Satu bug ditemukan dan diperbaiki oleh tes: `GET /api/memory?owner=<tak dikenal>` memutus koneksi tanpa respons; kini 400.

### 15.8 Pemeriksaan browser (data tiruan; Chrome 153 headless lewat CDP, Linux)

`tools/gui_check`: **77/77** pemeriksaan lama (tata letak, streaming, scroll, keyboard, kontras, mobile 390×844, zoom 200%/400%) dan **47/47** pemeriksaan fitur v0.4 (kartu jawaban, diskusi tidak menutup sendiri, salin lewat klik asli dengan papan klip dibaca kembali, sesi lama 6/6 dan tidak memicu inference, tahap C gagal/terpotong, tidak ada jawaban ganda setelah reload, panel Ingatan: filter, tambah, edit, nonaktifkan, hapus + konfirmasi + Escape, konflik, pemangkasan teks, simpan dari pesan/respons, tab dengan panah keyboard, dialog dan drawer pada mobile), tanpa galat konsol. Tangkapan layar diperiksa manual.

Ditemukan dan diperbaiki oleh pemeriksaan: CENTRAL DOGMA meluap horizontal pada 1024 px setelah perubahan CSS; panel Ingatan didominasi satu catatan panjang; dua kegagalan palsu karena skrip membaca status siklus sebelumnya (diperbaiki dengan menunggu siklus baru benar-benar mulai).

**Belum diuji:** Firefox/Safari, Windows, perangkat sentuh dan keyboard virtual sungguhan (hanya emulasi ukuran), pembaca layar, dan GUI dengan **model asli** (semua pemeriksaan browser memakai Ollama tiruan; model asli diuji lewat harness Python).

### 15.9 Kinerja terukur (RTX 4050 6 GB, `qwen2.5:3b`, 3 ulangan, satu kali ukur; bukan jaminan)

| konfigurasi | siklus selesai | median | maks |
|---|---|---|---|
| enam panggilan (baseline) | 43 | 9,9 dtk | 13,0 dtk |
| enam panggilan (Kandidat 2) | 46 | 10,3 dtk | 13,6 dtk |
| tujuh panggilan (v1, 2 lari) | 30 | 13,3 dtk | 17,3 dtk |
| tujuh panggilan (v2, 2 lari) | 29 | 13,2 dtk | 18,7 dtk |

Tahap C menambah kira-kira 3 dtk (satu jawaban ±100 kata). Pemuatan model pertama tidak dihitung (pemanasan 0,2 sampai 6,8 dtk).

### 15.10 Yang tidak dibuktikan

- Bahwa jawaban model **lebih baik** kecuali satu hal (format debat pada curhat) dan, di tahap C, pengurangan pembuka meta/"Anda"/suara persona oleh v2 pada sampel kecil (29-30 jawaban, satu pembaca untuk bacaan manual).
- Bahwa ingatan membuat jawaban lebih benar. Yang terbukti hanya bahwa prompt yang tepat dikirim ke agen yang tepat.
- Efek kalkulator terhadap model, efek menghapus kata "pengguna" dari prompt, dan efek mengembalikan `_B_CURHAT` (semuanya usulan eksperimen).
- Perilaku model lain, bahasa lain, Windows, atau pemakaian jangka panjang.


## 16. Stabilisasi v0.4.0a1 (sebelum fitur baru atau publikasi)

Tujuan: memperbaiki kesalahan yang sudah diketahui **sejauh bisa dibuktikan**, tanpa menjanjikan bahwa kesalahan model hilang. Versi tetap `0.4.0a1` (alfa eksperimental); perubahan ini belum membuatnya stabil.

### 16.1 Baseline yang dibekukan

Kode 0.4.0a1 apa adanya (`prompts.py` 26296db2f08a, `discussion.py` 91e350ccacbd, `memory.py`, `kinds.py`, `calc.py`, `personas.toml`), `qwen2.5:3b` (digest 357c53fb659c), Ollama 0.40.25, `num_ctx=4096`, `num_predict=220` (tahap C 3x), suhu bawaan, tujuh panggilan, ingatan aktif, kalkulator mati. Hash dan parameter: `eval/baseline_freeze.json`. Kasus: `eval/cases_v05.json` (21 kasus; "desain" = 8 kasus lama yang pernah dilihat, "validasi" = 7 kasus baru ditulis sebelum menjalankan perubahan apa pun, `validasi_calc` = 4 kasus ekspresi eksplisit, `validasi_ingatan` = 2 kasus koreksi terhadap ingatan). Baseline utama: 15 kasus × 3 ulangan = 90 siklus, 536 respons lengkap dan 87 jawaban akhir.

**Penilai** (`eval/score_v05.py`) dibekukan sebelum membandingkan. Vonis ("cukup" vs "belum cukup") dikalibrasi sekali terhadap 24 sampel bacaan manual saya (21/24 cocok; disetel pada sampel itu, jadi optimistis), lalu divalidasi pada **24 sampel baru tanpa menyetel: 19/24 cocok**, 2 berlawanan arah. Terhadap kunci kebenaran, bacaan manual saya benar 16/24 dan regex 15/24. Artinya regex layak sebagai proksi kasar, bukan pengukur presisi. Sesudah itu penilai tidak diubah selain opsi penyaring `--only`. `eval/score_v05b.py` (sapaan dengan nama agen, vokatif) ditulis **setelah** membaca baseline dan diterapkan identik ke semua kondisi; ia juga meremehkan (regex menghitung 0/18 padahal bacaan manual menemukan dua kasus, lihat 16.5).

Aturan analisis: angka mentah dengan penyebut; **tanpa p-value** (respons dalam satu siklus saling bergantung; pada §15 dua lari dengan prompt identik sudah "signifikan"); selisih dibaca terhadap derau yang diukur dari ulangan prompt identik; bacaan manual dilaporkan terpisah.

### 16.2 Inventaris issue (bukti baseline; angka dari lari baseline kecuali dinyatakan lain)

| # | Issue | Contoh reproduksi | Dampak | Dugaan penyebab | Verifikasi |
|---|---|---|---|---|---|
| 1 | Atribusi argumen tahap B salah | ASUKA: "REI menyarankan menyisihkan lebih dari 150.000 untuk helm" (REI tidak mengatakannya) | menyesatkan, tanggapan salah sasaran | batas model 3B; konstruksi pesan terbukti benar (tes) | audit manual 12 respons: 6 benar, 1 benar-tetapi-menyalin, 4 sebagian, 1 salah (≈58% benar; v0.2: 57%); proksi 129/266 cocok |
| 2 | Berbicara sebagai pengguna | "usaha pamanku"; "ibuku mengatakan aku harus lebih sabar" | agen mengaku situasi pengguna | model menyalin kalimat pengguna tanpa ganti kata ganti | regex 37/536 (kasar); bacaan manual |
| 3 | Identitas tertukar | persona: "Sebagai X" 1/533. **Sintesis menyapa pengguna dengan nama agen** ("Kamu, SHINJI,", "putriku"): 5/18 pada curhat (manual) | pengguna disapa sebagai orang lain, hubungan dikarang | vokatif "Kamu," bersama banyak nama pembicara di konteks | baca 18 jawaban akhir curhat |
| 4 | Penyalinan tanpa pertimbangan baru | ASUKA menyalin kalimat SHINJI hampir utuh | tahap B tanpa nilai tambah | model | proksi 8 menyalin agen lain + 8 diri dari 266; manual 1/12 |
| 5 | Fakta/batasan pengguna dilanggar | pengeluaran_ketat: "dapatkan headphone secara kredit" padahal "tidak mau berutang" | rekomendasi melanggar batas | model | regex: respons 20/173, sintesis 8/27. **Baca manual 8 yang ditandai: 2 pelanggaran nyata**, 6 negasi atau deskripsi risiko; regex menghitung berlebih |
| 6 | Perubahan fakta tidak diterapkan | ingatan "tabungan Rp3.000.000", pesan: "Ralat: tabunganku Rp4.500.000" | jawaban memakai angka lama | ingatan lama berdampingan dengan pesan baru | siklus 1 kasus ingatan: nilai lama muncul di 8/54 respons, hanya nilai lama 5/54 |
| 7 | Hitungan dan perbandingan salah | kos Rp700.000 vs sisa Rp770.000 dijawab "belum cukup" | vonis salah | 3B lemah pada aritmetika dan perbandingan | vonis diskusi benar/salah/tak tegas 99/66/44 dari 209; sintesis 17/12/4 dari 33 |
| 8 | Curhat ditanggapi dengan format keputusan | "Syarat yang akan mengubah posisiku adalah jika…" untuk "aku sedih nilaiku 70" | respons kering, tidak menanggapi perasaan | tugas A/B yang memaksa posisi-alasan-syarat; **dan klasifikasi curhat meleset** (lihat 16.3) | debat bocor 3/108 respons curhat; recall klasifikasi 22/30 |
| 9 | Sintesis mengulang atau menambah kesalahan | mayoritas agen salah → sintesis salah | jawaban akhir menggandakan kesalahan | sintesis dari masukan yang sama | mayoritas salah→sintesis salah 7 dan koreksi 3; mayoritas benar→sintesis salah 4 dari 18 |
| 10 | Respons terpotong | respons B melewati 220 token | siklus berhenti (gagal) | model melebihi 40-70 kata | 3/90 siklus gagal, 3/536 respons; jawaban akhir 0/87 |
| 11 | Kesalahan penyimpanan/ingatan/GUI | (dicari lewat audit 16.3) | | | tes invarian, 11 pemeriksaan ingatan asli, 9 pemeriksaan GUI model asli |

### 16.3 Audit kebenaran fungsional (sebelum mengubah prompt)

Diperiksa dengan tes baru (13 tes, `tests/test_stabil.py` dan tambahan) dan bacaan payload nyata: isolasi `messages` dan identitas per request (sudah dikunci tes); sintesis siklus 2 hanya memuat respons siklus 2 (respons siklus 1 tidak ada sebagai kutipan agen) dan tidak memuat respons terpotong dari siklus gagal sebelumnya; pembatalan atau kegagalan pada **tiap** dari tujuh panggilan: hanya respons lengkap tersimpan, tidak ada sintesis parsial, catatan posisi otomatis hanya dari respons B yang lengkap; catatan nonaktif/tergantikan tidak masuk prompt; pesan terbaru tidak pernah terpotong walau ingatan dan riwayat besar (ctx 3072); ingatan lintas sesi dan isolasi antaragen pada payload model asli (11/11, §15.6).

**Bug mekanisme yang ditemukan dan terbukti: klasifikasi jenis pesan melewatkan curhat.** Pada set berlabel mandiri 60 pesan (`eval/kinds_labeled.json`, ditulis tanpa melihat keluaran model): recall curhat **22/30**, salah-positif 0/30. Delapan pesan emosional ("iri", "ragu pada diri", "hampir menyerah", "terpuruk", "kewalahan", "terbebani", "sendirian", "kecil hati") tidak terdeteksi sehingga mendapat petunjuk debat. Leksikon diperluas dengan kosakata emosi umum: **30/30 recall dan 0/30 salah-positif pada set yang sama, tetapi karena saya menulis kosakata itu sambil melihat set tersebut, angka itu optimistis.** Diukur satu kali pada set penahan 20 pesan baru (`eval/kinds_holdout.json`): **recall 7/10 sebelum dan 7/10 sesudah, salah-positif 0/10**. Jadi perluasan tidak terbukti menggeneralisasi; pendekatan kata kunci tampaknya punya batas ±70% pada pesan baru. Perubahan dipertahankan (tidak menambah salah-positif) dengan status terbatas.

Tidak ditemukan bug lain pada penyimpanan, status siklus, anggaran konteks, reload, atau GUI pada audit ini. GUI dengan **model asli** (`tools/gui_check/check_real.js`, database sementara): 9/9 lulus, siklus 11 dtk, progres 7/7, jawaban tampil dan tersalin, reload tanpa duplikasi, simpan dan hapus ingatan, tanpa galat konsol.

### 16.4 Eksperimen (satu komponen per kandidat; maksimal dua per masalah)

| Masalah | Hipotesis | Kandidat (satu komponen) | Hasil (angka mentah) | Keputusan |
|---|---|---|---|---|
| #8, #1 curhat tahap B: perasaan dialamatkan ke agen lain | teks tugas B curhat ambigu ("cocok dengan perasaanmu") | **C-1** teks B menegaskan perasaan milik penulis pesan; **C-2** kembalikan B ke bentuk baku | tahap B salah-alamat (regex): baseline 10/54, **C-1 1/54**, C-2 2/51; format debat: baseline 3/108, **C-1 0/108**, **C-2 15/105**. Lari akhir (teks C-1 yang sama): debat 0/108, salah-alamat B 6/54. Manual 12 respons tiap kondisi: salah-alamat perasaan 5/12 → 2/12; "pengguna" orang ketiga 3/12 → 0/12; **tetapi** istilah "penulis pesan" bocor ke teks 0 → 3/12 dan satu artefak markup | **C-1 diadopsi** (makna: siapa yang merasakan, membaik; biaya: gaya canggung). C-2 ditolak (debat kembali) |
| #3 sintesis menyapa dengan nama agen / vokatif "Kamu," | kalimat "Sapa dia dengan 'kamu'" memicu vokatif | **S-A1** ganti kalimat sapaan; **S-A2** pesan penulis dipindah ke akhir | replay dengan masukan identik, dua ulangan: kontrol nama agen 2 dan 4 dari 87, vokatif 44 dan 53; S-A1 nama agen 0 dan 0, vokatif 4 dan 7, **tetapi pembuka meta 22 dan 24 vs kontrol 14 dan 12**; S-A2 nama agen **6 dan 5** (lebih buruk). Bacaan manual 18 jawaban curhat S-A1: regex 0/18 padahal ≥2 sapaan "…, SHINJI", sapaan "penulis"/"pengguna" dan artefak `<SHINJI>` tetap ada, satu pembalikan peran ("Sebagai informasi, kamu harus memberikan pendapat…") | **tidak diadopsi** (manfaat tidak terbukti, regex meremehkan, makna kadang memburuk) |
| #9, #7 sintesis mengulang/menambah kesalahan hitung | masukan tahap A (draf) menambah derau; atau aturan ketidaksepakatan angka | **S-B1** hanya respons tahap B; **S-B2** satu butir aturan angka/ketidaksepakatan | vonis sintesis benar/salah/tak tegas (dari 33; dua ulangan): kontrol 17/14/2 dan 19/10/4; S-B1 16/9/8 (satu ulangan; tak tegas naik); S-B2 22/10/1 dan 16/14/3; rentang S-B2 tumpang-tindih dengan kontrol | **tidak diadopsi** (di dalam derau) |
| #6 perubahan fakta tak diterapkan terhadap ingatan lama | header "pesan terbaru berlaku" tidak cukup | **M-1** tandai ingatan yang tampak diganti pesan; **M-2** jangan kirim ingatan itu | nilai lama di siklus 1: baseline 8/54 (hanya lama 5), M-1 4/54 (hanya lama **0**); tetapi vonis benar diskusi baseline 56, M-1 **45**, M-2 **48** dari 108 (tak tegas 19 → 31 pada M-1); sintesis benar 13 → 8 dan 7 dari 18 | **tidak diadopsi**: sasaran sempit tercapai (M-1) dengan harga lebih banyak keraguan dan vonis benar yang turun |
| #7 hitungan eksplisit | memberi hasil alat mengurangi salah hitung | **K-1** hasil hitung pesan terbaru; **K-2** + dua pesan sebelumnya | 4 kasus, 3 ulangan: angka kunci pada respons baseline 59/144 → K-1 **94/135** → K-2 83/132; saran utang respons 9/108 → 2/99 → 6/99; **vonis diskusi benar 61 → 61 → 44** dari ~140; vonis sintesis benar/salah 13/5 → 10/10 → 7/7; respons terpotong 0 → 3 → 3 | **tetap mati secara bawaan**: angka benar muncul, tetapi model tetap salah membandingkan |
| #10 terpotong | batas 220 token mepet | (tidak diuji) | tingkat dasar 3/90 siklus; pada ukuran sampel ini efek kecil tak terukur | tanpa kandidat; mitigasi pengguna `--num-predict` |

### 16.5 Regresi akhir (konfigurasi diadopsi, 15 kasus × 3 ulangan, bawaan)

Perbedaan kode dari baseline hanya teks tahap B curhat dan leksikon curhat; pada kasus lain prompt identik sehingga selisihnya adalah derau.

| metrik | baseline | akhir |
|---|---|---|
| siklus gagal / respons persona terpotong / jawaban akhir terpotong | 3/90 / 3/536 / 0 | 4/90 / 4/540 / 0 |
| membuka "Sebagai" | 1/533 | 1/536 |
| vonis diskusi benar / salah / tak tegas | 99 / 66 / 44 dari 209 | 85 / 77 / 52 dari 214 (**prompt identik: derau ±14**) |
| vonis sintesis benar / salah / tak tegas | 17 / 12 / 4 dari 33 | 15 / 13 / 6 dari 34 |
| saran utang: respons / sintesis (regex, berlebih) | 20/173 / 8/27 | 15/177 / 5/27 |
| sintesis: mayoritas salah → sintesis salah / koreksi | 7 / 3 | 9 / 1 |
| atribusi B proksi cocok / tidak cocok | 129 / 87 dari 266 | 136 / 89 dari 270 |
| menyalin agen lain / diri | 8 / 8 | 13 / 8 |
| **curhat: debat / salah-alamat tahap B / suara pengguna / nama asing** | **3/108 / 10/54 / 7/108 / 18/108** | **0/108 / 6/54 / 2/108 / 5/108** |
| curhat sintesis: nama agen atau hubungan karangan (regex) | 4/18 | 1/18 |
| sintesis gaya: pembuka meta / "pengguna" / "Anda" | 6/87 / 34/87 / 9/87 | 15/86 / 36/86 / 5/86 (pembuka meta 6 pada baseline adalah pencilan: pemutaran ulang prompt sama memberi 14, 12, 15) |

Tidak ada regresi di luar derau pada identitas, fakta, atribusi, dan pembatalan (tes invarian 7 titik pembatalan lulus). Metrik curhat membaik pada dua lari terpisah, tetapi besarnya tidak stabil (salah-alamat tahap B 1/54 lalu 6/54 dengan teks sama).

### 16.6 Status akhir per issue

| # | Issue | Status | Bukti sebelum → sesudah | Sisa |
|---|---|---|---|---|
| 1 | Atribusi tahap B (non-curhat) | **Masih terbuka** | ≈58% benar manual; proksi 129/266 → 136/270 | tidak ada kandidat dengan hipotesis yang bisa diuji selain ukuran model |
| 1b | Perasaan dialamatkan ke agen lain (curhat B) | **Membaik tetapi belum selesai** | 10/54 → 1/54 dan 6/54; manual 5/12 → 2/12 | derau besar; "penulis pesan" bocor ke teks |
| 2 | Berbicara sebagai pengguna | **Masih terbuka** | curhat 7/108 → 8/108 (kandidat), 2/108 (akhir): derau | |
| 3 | Identitas tertukar (persona) | **Belum dapat direproduksi** | "Sebagai" 1/533 | |
| 3b | Sintesis menyapa dengan nama agen | **Membaik tetapi belum selesai** | curhat 5/18 manual → 1/18 pada lari C-1 (manual) | belum dibaca manual pada lari akhir; vokatif "Kamu," tetap |
| 4 | Penyalinan | **Masih terbuka** | 8+8/266 → 13+8/270 | |
| 5 | Batasan pengguna dilanggar | **Masih terbuka** | respons 20/173 → 15/177 (regex berlebih; manual: 2 dari 8 nyata) | |
| 6 | Perubahan fakta tak diterapkan | **Masih terbuka** | nilai lama 8/54; M-1 menekannya tetapi memburuk vonis | |
| 7 | Hitungan/perbandingan | **Masih terbuka (keterbatasan model)** | vonis benar ≈47%/salah 32% | kalkulator memberi angka, bukan keputusan |
| 8 | Curhat berformat keputusan | **Membaik tetapi belum selesai** | debat bocor 3/108 → 0/108 (14/36 pada v0.4 awal); recall deteksi baru 7/10 | ±30% curhat baru tetap mendapat petunjuk debat |
| 9 | Sintesis mengulang/menambah kesalahan | **Masih terbuka** | mayoritas salah→sintesis salah 7 dan 9 | dua varian prompt tak terbukti |
| 10 | Terpotong | **Masih terbuka (tingkat rendah)** | 3/90 dan 4/90 siklus gagal; jawaban akhir 0 | tanpa kandidat |
| 11 | Penyimpanan/ingatan/GUI | **Fixed dan terverifikasi** untuk satu bug (klasifikasi; lihat 8) dan tidak ada bug lain ditemukan | tes invarian, 11/11 ingatan asli, 9/9 GUI model asli | |

### 16.7 Hambatan dan rekomendasi

Hambatan: (a) banyak kegagalan (hitungan, perbandingan, atribusi) tampak sebagai **batas kemampuan model 3B**, bukan bug prompt atau aplikasi; (b) derau antar-lari pada prompt identik sama besar dengan sebagian besar efek yang dicari (vonis diskusi 99 vs 85; pembuka meta 6 vs 12-15), sehingga hanya perubahan besar dan konsisten yang bisa dipertahankan; (c) penilai otomatis kasar (regex menghitung berlebih pada utang dan meremehkan pada sapaan), jadi keputusan bertumpu pada bacaan manual yang kecil dan tidak buta; (d) klasifikasi kata kunci mentok ±70% pada pesan baru.

Rekomendasi: (1) evaluasi lebih besar (>= 10 ulangan) dengan pelabelan manual buta sebelum mengubah prompt lagi; (2) uji model yang lebih besar (v0.5) karena hambatan utama tampak kapasitas; (3) rapikan kebocoran "penulis pesan" (satu eksperimen: pakai kata lain atau tanpa kata sebutan); (4) tingkatkan deteksi curhat dengan set penahan yang lebih besar, tanpa menyetel pada set itu; (5) bila kalkulator mau diaktifkan, evaluasi pada pesan nyata dan perlakukan hasilnya sebagai data, bukan keputusan; (6) tetap beri label eksperimental dan jangan menaikkan versi sebagai tanda stabil.

### 16.8 Tes yang benar-benar dijalankan (stabilisasi)

200 tes Python + 8 tes node lulus (tanpa GPU): +13 tes baru (invarian sintesis/pembatalan/ingatan, tabel konflik ingatan dan tiga mode, kalkulator riwayat, klasifikasi pada set berlabel, petunjuk tahap B per jenis). Pemeriksaan browser (Ollama tiruan): 47/47 dan 77/77. GUI dengan model asli: 9/9. Evaluasi model asli: baseline 15 kasus × 3; kandidat curhat 2 × (3 kasus × 3); kalkulator 2 × (4 × 3); ingatan 2 × (3 × 3); replay sintesis 5 varian + 4 ulangan (87 siklus tiap pemutaran); regresi akhir 15 × 3. Lari kandidat berjalan bersamaan di satu GPU sehingga **waktu tidak dilaporkan dari lari itu**.

## 17. Stabilisasi lanjutan: lingkup ingatan, ketersediaan ingatan, "didengarkan dulu"

Pemicu: penelusuran pemakaian nyata (sesi 3 sampai 5, data pribadi; kasus dan jejak ada di luar repositori, `~/.local/share/magi/regresi/`). Model `qwen2.5:3b`, versi tetap 0.4.0a1. Semua penilai regex di bagian ini adalah proxy kasar yang dibekukan sebelum perbandingan; sampel dibaca manual. Tanpa uji signifikansi; angka mentah dengan penyebut. Lari berbagi satu GPU, jadi waktu tidak dilaporkan. "Sebelum" = salinan kode sebelum ketiga perubahan.

Dibedakan: **bug aplikasi** (input/seleksi/UI), **kepatuhan model**, **regresi**.

### 17.1 Perubahan 1: lingkup ingatan di dialog (DITERIMA, bug aplikasi, terverifikasi)
- Temuan: preferensi disimpan dengan lingkup "sesi" (bawaan dialog), sehingga tidak pernah sampai ke sesi baru.
- Perubahan: pilihan "Sesi ini" / "Semua sesi" terlihat dengan penjelasan dampak; untuk teks bergaya preferensi muncul petunjuk yang hanya menawarkan "Semua sesi" (tidak mengubah sendiri); konfirmasi setelah simpan menyebut jenis, pemilik, lingkup; lingkup wajib eksplisit di API. Ingatan lama pengguna tidak diubah.
- Bukti: payload aktual (`--debug-payload`, direkam dari request sungguhan) pada GUI model asli: preferensi global dari dialog sampai ke 7/7 request sesi baru (`check_real.js` S1 sampai S6).

### 17.2 Perubahan 2a: seleksi preferensi gaya (DITERIMA, bug aplikasi)
- Temuan: seleksi ingatan berbasis kata sama membuang preferensi gaya jika pesan tidak berbagi kata (pesan nyata: "preferensi apa yang tersimpan").
- Perubahan: `memory.is_preference` (pola sempit; hanya fakta buatan pengguna) selalu menyertakan preferensi gaya.
- Bukti (payload aktual, kasus ketersediaan, 5 ulangan × 7 request): ingatan lintas sesi masuk request 0/35 → 35/35; dipakai dalam respons 0/30 → 29/30 (v1) dan 27/30 (v2). Ingatan nonaktif dan ingatan sesi lain tidak masuk (0/35).

### 17.3 Perubahan 2b: catatan status ingatan di prompt (DIBATALKAN, default mati)
Dua kandidat (batas dua): v1 "tidak ada ingatan yang berlaku di sesi ini"; v2 menambahkan "itu tidak berarti pengguna belum pernah menyimpan". Kalimat asli pengguna, 8 ulangan, 56 jawaban per sel:

| kondisi | sebelum: karangan / klaim kosong tanpa batas | v1 | v2 |
|---|---|---|---|
| tanpa ingatan | 2 / 1 | 1 / 1 | 0 / 17 |
| ingatan di sesi lain | 0 / 0 | 2 / 10 | 0 / 14 |

Kandidat menurunkan karangan isi preferensi (berita, excel, database) sedikit (angka kecil), tetapi model lebih sering menyimpulkan "pengguna tidak punya ingatan", persis keliru yang hendak dicegah. Tidak ada keuntungan jelas, maka `Discussion(memory_note=False)` bawaan; kode dan tes dipertahankan sebagai opsi. Instruksi "jangan mengarang" bukan jaminan. Karangan "format berita" dari pemakaian nyata **belum dapat dijamin hilang** (tersisa 0 sampai 2/56 pada kondisi tanpa ingatan).
UI tetap menunjukkan keadaan retrieval yang sebenarnya: "Ingatan dipakai" memuat kind, pemilik, lingkup; label "Tanpa ingatan" bila tidak ada yang dikirim (`check_v04.js` M11).

### 17.4 Perubahan 3: "didengarkan dulu" (SEBAGIAN: teks A curhat diterima; varian prompt dibatalkan)
- Temuan: teks tahap A curhat mewajibkan "satu hal kecil yang mungkin membantu" dan "pertanyaan lembut", bertentangan dengan permintaan didengarkan dulu; tahap B/sintesis memakai "penulis pesan".
- Diterima: teks A curhat tidak lagi mewajibkan saran/pertanyaan ("tidak wajib"). Ini konfigurasi yang diukur pada kontrol curhat reguler (3 kasus × 3 ulangan, bukan "didengarkan"): salah-alamat tahap B 6/54 → 4/54; debat 1/108 → 0/108; suara pengguna (A+B) 3/108 → 7/108; diagnosis 0/108 → 1/108; sintesis: suara pengguna 1/18 → 2/18, diagnosis 0/18 → 3/18, nama asing 4/18 → 10/18. **Campuran dan dalam derau; dipantau, bukan terbukti bersih.**
- Dibatalkan (default mati, `Discussion(listen_prompts=False)`): detektor `kinds.wants_listening/listening_mode` + varian A/B/sintesis "meminta didengarkan dulu". Pada 4 kasus × 3 ulangan (21 siklus tanpa saran), konfigurasi akhir: tanda tanya di respons 49/126 → 6/126; kata saran/langkah di respons 68/126 → 47/126; di jawaban akhir 18/21 → 13/21 (**tetap tinggi**); pengecualian bila pengguna meminta saran tetap bersaran (16/18, 3/3 akhir). Namun salah-atribusi perasaan naik. Regex menandai 1/126 → 14/126; bacaan manual: sekitar 7 dari 14 kesalahan nyata (mis. "ASUKA mengatakan perasaan kehilangan kucingmu sangat menyakitinya", "Aku mengerti perasaanmu, SHINJI", suara pengguna), sisanya laporan benar. Lari sebelumnya (tanpa pemulihan frasa) menunjukkan 3 nyata dari 8 tertandai. Sesuai aturan (jangan menerima regresi atribusi demi mengurangi pertanyaan), tidak diaktifkan.
- Frasa "penulis pesan": mengganti dengan "orang yang menulisnya" menaikkan salah-alamat/suara pengguna/nama asing pada kontrol (tahap B 6/54 → 9/54; sintesis suara pengguna 1/18 → 5/18), maka **dikembalikan**. Kebocoran istilah ke teks tetap ada (tercatat). Kata ganti "gua/gue" dipakai agen untuk dirinya: 0/126 sebelum dan sesudah.

### 17.5 Status akhir
| Issue | Status |
|---|---|
| Preferensi lintas sesi tidak sampai (lingkup dialog) | **Fixed & verified** (payload aktual 7/7) |
| Preferensi gaya terbuang oleh seleksi kata | **Fixed & verified** (0/35 → 35/35 request) |
| Agen mengarang isi preferensi tersimpan ("format berita") | **Masih terbuka** (catatan prompt tidak terbukti; dinonaktifkan) |
| Model menyatakan "tidak ada ingatan" saat ingatan ada di sesi lain | **Masih terbuka**; catatan prompt malah menaikkan (1 → 10 sampai 14/56) |
| Teks A curhat memaksa saran/pertanyaan | **Membaik, belum selesai** (diterima; efek sampingnya dipantau) |
| Tetap memberi saran saat diminta didengarkan | **Masih terbuka** (jawaban akhir 13/21 bersaran pada konfigurasi yang dibatalkan; pada konfigurasi aktif tidak diperbaiki) |
| Istilah "penulis pesan" bocor | **Masih terbuka** (penggantian menaikkan salah-atribusi) |
| Hitungan/perbandingan salah; fakta karangan; propagasi lewat riwayat; sintesis mengulang kesalahan | **Masih terbuka** (tidak disentuh) |

### 17.6 Tes yang dijalankan
228 tes Python lulus (+28: lingkup/payload GUI, ketersediaan ingatan, preferensi, didengarkan dulu), 8 tes node. Browser (Ollama tiruan): `check_v04.js` 58/58 dan `check_gui.js` 77/77. GUI dengan model asli `check_real.js` 15/15 (termasuk payload aktual sesi baru). Lari evaluasi: ketersediaan 5 kasus × 5 ulangan × 3 konfigurasi, kalimat asli 2 kasus × 8 ulangan × 3, "didengarkan" 4 × 3 (tiga konfigurasi), kontrol curhat 3 × 3 (tiga konfigurasi), kasus lokal 1 × 5 (dua konfigurasi). Hambatan: n kecil, penilai proxy, satu model 3B.

### 17.7 Persiapan publikasi: audit privasi dan berkas yang tidak dipublikasikan

Audit isi (bukan hanya nama berkas) pada calon berkas publik: pemindaian pola jalur rumah, nama pengguna, alamat surel, dan pola kunci rahasia (tidak ada temuan), serta pencocokan potongan enam kata dari pesan, ingatan, dan kasus regresi nyata pengguna terhadap seluruh berkas teks proyek.
- **Temuan:** beberapa kalimat uji saya adalah salinan sedikit diubah dari kalimat percakapan nyata (kalimat preferensi gaya, permintaan "didengarkan dulu", satu pertanyaan uji).
- **Penanganan:** kalimat di tes dan skrip pemeriksaan browser (`tests/test_gui_memory.py`, `tests/test_ketersediaan.py`, `tests/test_didengar.py`, `tools/gui_check/check_v04.js`, `check_real.js`) diganti kalimat fiktif bermakna sama; 228 tes Python tetap lulus dan `check_v04.js` tetap 58/58. Kalimat di dokumen ini tidak dikutip.
- **Tidak dipublikasikan (dikeluarkan lewat `.gitignore`, salinan lokal utuh):** **seluruh `eval/results/`** (53 berkas, sekitar 6 MB; memuat keluaran model mentah dan sebagian turunan percakapan nyata), serta `eval/cases_ketersediaan.json` dan `eval/cases_dengar.json`. Yang dipublikasikan: pelari, penilai yang dibekukan, dan kasus fiktif yang sudah diperiksa (`cases.json`, `cases_v04.json`, `cases_v05.json`, `kinds_*.json`, `baseline_freeze.json`). Konsekuensi: **semua angka di dokumen ini (§1 sampai §17) tidak dapat diverifikasi dari berkas mentah memakai repositori publik saja**; perlakukan sebagai laporan pengelola. Lari ulang dari kasus fiktif akan menghasilkan angka berbeda (derau antar-lari besar). Belum ada versi sintetis dari kasus pribadi. Petunjuk: `eval/README.md`.
- Jejak dan kasus regresi nyata tetap di luar proyek (`~/.local/share/magi/regresi/`); tidak ada yang dipindahkan.
- Tangkapan layar lama (pra-stabilisasi dan v0.3) dikeluarkan dari publikasi; yang dipakai README dibuat ulang dari GUI saat ini dengan data fiktif (`tools/gui_check/screenshots.js`).
- Dua database uji lokal di akar proyek (`persona-test.db`, `smoke.db`) berisi teks percakapan; tidak dipublikasikan (`*.db` diabaikan).
Audit ini mengurangi risiko, tidak membuktikan ketiadaan data pribadi.
