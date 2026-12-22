# Varian yang dicoba dan DIBATALKAN: hapus contoh pembuka (Eksperimen 1)

Status: tidak dipakai (lihat EVALUATION.md §11). Disimpan hanya untuk reproduksi.

Perubahan tunggal pada `src/magi/prompts.py`, fungsi `system_prompt`, baris "Bentuk:":

```diff
-... Kalimat pertama langsung berisi posisi atau argumen; tanpa perkenalan diri dan tanpa deskripsi sifatmu (contoh pembuka: "Aku condong ...", "Menurutku ...", atau langsung menyebut pilihan).
+... Kalimat pertama langsung berisi posisi atau argumen; tanpa perkenalan diri dan tanpa deskripsi sifatmu.
```

Hasil kandidat: `eval/results/exp1-candidate.json` (hash `prompts.py` = `759585baadc8`). Baseline: `exp1-baseline.json` (`2381fb4ef80e`).
