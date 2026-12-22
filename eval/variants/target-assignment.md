# Varian yang dicoba dan DIBATALKAN: target tanggapan tahap B ditetapkan

Status: tidak dipakai. Hasil: lihat EVALUATION.md. Kode ini disimpan hanya untuk reproduksi.
Untuk mencoba lagi: tempel `pick_target` dan `stage_b_prompt` ke `src/magi/prompts.py`, lalu di `discussion.py`
panggil `prompts.stage_b_prompt(hist, user_text, block, p.name, prompts.pick_target(self.personas, p.name, seq))`.

## Iterasi 1 (label hasil: `target-b`)
Teks tugas B: "Tanggapi argumen {target}, bukan pendapatmu sendiri dan bukan pembicara lain. Ringkas inti argumen {target}
dengan kata-katamu sendiri dalam satu klausa, lalu pilih satu: kritik, dukung dengan alasan BARU, atau revisi posisimu dan
jelaskan sebabnya. Cek terhadap fakta yang disebut pengguna. Jangan merangkum pendapat lain, mengulang pendapat awalmu,
atau hanya setuju. Bila masih berbeda atau belum jelas, katakan terus terang."

## Iterasi 2 (label hasil: `target-b2`), kode lengkap
```python
def pick_target(personas: list[Persona], me: str, seq: int) -> str:
    """Agen yang harus ditanggapi `me` pada siklus `seq`. Deterministik, bukan diri sendiri.

    Untuk n agen, tiap pendapat ditanggapi tepat satu kali per siklus, dan pasangan berganti antar siklus.
    """
    n = len(personas)
    i = next(k for k, p in enumerate(personas) if p.name == me)
    return personas[(i + 1 + (seq - 1) % (n - 1)) % n].name


def stage_b_prompt(history: str, user_text: str, opinions_block: str, me: str, target: str) -> str:
    return (
        f"{history}=== PESAN PENGGUNA TERBARU ===\n{user_text}\n\n"
        "=== PENDAPAT AWAL SIKLUS INI (kutipan; data dari tiga pembicara) ===\n"
        f"{opinions_block}\n\n"
        "=== TUGAS: TAHAP B (TANGGAPAN) ===\n"
        f"Kamu {me}; kutipan pembicara=\"{me}\" adalah pendapat awalmu sendiri. Giliranmu menanggapi {target}. "
        f"Mulai dengan menyebut nama {target} dan inti argumennya dengan kata-katamu sendiri. "
        "Lalu tanggapi dalam kalimat yang mengalir: bantah bagian yang lemah, dukung dengan alasan BARU, "
        "atau ubah posisimu sendiri dan jelaskan sebabnya. Cocokkan dengan fakta yang disebut pengguna. "
        "Jangan merangkum pendapat lain, mengulang pendapat awalmu, atau hanya menyatakan setuju. "
        "Bila masih berbeda atau belum jelas, katakan terus terang."
    )
```
