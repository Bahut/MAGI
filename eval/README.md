# eval/: evaluasi kualitas jawaban (model asli)

Isi folder ini: pelari (`run_eval.py`), penilai yang dibekukan sebelum perbandingan (`score*.py`), dan kasus **fiktif** yang ditulis untuk proyek ini (`cases.json`, `cases_v04.json`, `cases_v05.json`, `kinds_*.json`, `baseline_freeze.json`). Angka dan interpretasinya ada di [../EVALUATION.md](../EVALUATION.md).

## Hasil mentah tidak dipublikasikan (sementara)

`eval/results/` **tidak ada di repositori publik** (diabaikan lewat `.gitignore`). Alasannya: ukuran besar (sekitar 6 MB) dan memuat keluaran model mentah; sebagian lari juga memakai kalimat yang diturunkan dari percakapan pribadi. Salinan lokal pengelola tetap utuh. Akibatnya:

- Angka di EVALUATION.md **tidak dapat diverifikasi dari berkas mentah** hanya dengan repositori ini. Perlakukan sebagai laporan, bukan bukti yang dapat diperiksa pihak luar.
- Dua berkas kasus (`cases_ketersediaan.json`, `cases_dengar.json`) tidak dipublikasikan; EVALUATION.md §17 memakai keduanya.
- Belum ada versi sintetis dari kasus pribadi. Bila dibuat nanti, hasil lari ulangnya harus dilaporkan sebagai hasil baru, bukan sebagai angka yang sama.

## Menjalankan ulang

Perlu Ollama aktif dan model terpasang. Hasil akan berbeda (derau antar-lari besar pada model 3B; lihat EVALUATION.md).

```bash
python3 eval/run_eval.py --label saya --reps 3 --synthesis on --memory on --cases eval/cases_v05.json
python3 eval/score_v05.py saya=eval/results/saya.json
```

`run_eval.py` menulis ke `eval/results/` (dibuat bila belum ada). Jangan menyimpan lari berisi percakapan nyata di dalam proyek; gunakan `--out <folder-di-luar-proyek>`.
