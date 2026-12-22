# Varian v0.4 yang diuji dan tidak dipakai (arsip)

Ini salinan `prompts.py` pada saat varian diuji, disimpan sebagai `.txt` agar tidak ikut diimpor. Bukan kode aktif.

| Berkas | Isi | Alasan diarsipkan |
|---|---|---|
| `v04_c1_prompts_all_kinds.py.txt` | Kandidat 1: petunjuk tugas khusus untuk curhat, **fakta, keputusan, dan ide** | Hanya bagian curhat terbukti; sisanya tidak membaik secara andal (EVALUATION.md §15.3). Bagian curhat dipakai di kode aktif. |
| `v04_synth_v1_prompts.py.txt` | Prompt sintesis v1 (dengan teks tahap A/B bentuk akhir) | Digantikan v2; pembuka meta, "pengguna", "Anda", dan suara persona jauh lebih sering (EVALUATION.md §15.5). |

Mengembalikan v1: salin `synth_system_prompt`, `synth_prompt`, dan label di `render_user_context` dari berkas v1 ke `src/magi/prompts.py`, lalu jalankan ulang `eval/score_synth.py`.
