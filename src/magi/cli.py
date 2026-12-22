"""Antarmuka terminal MAGI (stdlib + kode warna ANSI)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from . import config as cfgmod
from . import instance, memory
from .discussion import Discussion, Observer, PromptTooLong
from .ollama import DEFAULT_ENDPOINT, OllamaClient, OllamaError, OllamaUnavailable
from .personas import Persona, PersonaError, describe_source, load_personas
from .store import COMPLETED, FAILED, M_ACTIVE, M_SUPERSEDED, SHARED, STOPPED, Store, default_db_path

ANSI = {"red": "31", "green": "32", "yellow": "33", "blue": "34", "magenta": "35", "cyan": "36", "white": "37"}
STAGE_LABEL = {"A": "TAHAP A - PENDAPAT AWAL (tiap agen menjawab tanpa melihat yang lain)", "B": "TAHAP B - TANGGAPAN (semua agen membaca ketiga pendapat awal)",
               "C": "TAHAP C - JAWABAN MAGI (disusun dari keenam respons; bukan persona keempat)"}

HELP = """Perintah:
  /help          bantuan ini
  /new           mulai sesi baru (sesi lama tetap tersimpan)
  /sessions      daftar sesi
  /load <id>     lanjutkan sesi
  /history       riwayat sesi aktif
  /personas      profil ketiga agen
  /model         lihat / ganti model aktif
  /ingatan                        daftar ingatan (semua pemilik, termasuk nonaktif)
  /fakta <sesi|semua> <teks>      simpan fakta tentang dirimu (dibaca ketiga agen)
  /catatan <AGEN> <sesi|semua> <teks>   catatan pribadi satu agen (hanya dibaca agen itu)
  /lupakan <id>   nonaktifkan ingatan   /aktifkan <id>   aktifkan lagi   /hapus-ingatan <id>   hapus
                  (mengedit ingatan: pakai GUI, TERMINAL DOGMA > Ingatan)
  /exit          keluar (Ctrl+C saat diskusi = hentikan siklus)

Tentang MAGI:
  SHINJI, ASUKA, dan REI adalah persona AI yang dijalankan oleh SATU model lokal
  secara bergiliran. Mereka bukan tiga pikiran independen, bukan manusia, dan bukan
  anggota keluarga. Kesepakatan mereka BUKAN bukti kebenaran; periksa fakta penting
  sendiri. Keputusan akhir ada padamu.
  Satu pesan = 7 panggilan model berurutan (3 pendapat awal, 3 tanggapan, 1 jawaban MAGI), jadi lebih lambat
  dari chatbot biasa. Jawaban MAGI hanya disusun bila keenam respons lengkap.
  Setelah satu siklus selesai, balas untuk menantang argumen atau menambah informasi."""


class Term:
    def __init__(self) -> None:
        self.tty = sys.stdout.isatty()
        self.color = self.tty and "NO_COLOR" not in os.environ
        if sys.platform == "win32":
            os.system("")  # mengaktifkan ANSI di konsol Windows modern
        for s in (sys.stdout, sys.stderr):
            try:
                s.reconfigure(errors="replace")
            except Exception:
                pass

    def c(self, text: str, color: str | None = None, bold: bool = False) -> str:
        if not self.color:
            return text
        codes = ([ "1"] if bold else []) + ([ANSI[color]] if color else [])
        return f"\033[{';'.join(codes)}m{text}\033[0m" if codes else text

    def out(self, text: str = "", end: str = "\n") -> None:
        print(text, end=end, flush=True)


class TerminalObserver(Observer):
    def __init__(self, term: Term):
        self.t = term
        self.started: set[str] = set()

    def _label(self, p: Persona) -> str:
        return self.t.c(f"[{p.name}]", p.color, bold=True)

    def stage(self, stage: str) -> None:
        self.t.out("\n" + self.t.c(f"== {STAGE_LABEL[stage]} ==", bold=True))

    def agent_start(self, p: Persona, stage: str) -> None:
        self.started.discard(p.name)
        if self.t.tty:
            self.t.out(f"{self._label(p)} memproses...", end="")
        else:
            self.t.out(f"[{p.name}] memproses...")

    def token(self, p: Persona, text: str) -> None:
        if p.name not in self.started:
            self.started.add(p.name)
            self.t.out(("\r\033[K" if self.t.tty else "") + f"{self._label(p)} ", end="")
        self.t.out(text, end="")

    def agent_done(self, p: Persona, stage: str, text: str) -> None:
        self.t.out()

    def agent_truncated(self, p: Persona, stage: str, text: str) -> None:
        self.t.out(self.t.c("\n  [TERPOTONG oleh batas output; disimpan sebagai truncated, bukan pendapat lengkap]", "yellow"))

    def agent_abort(self, p: Persona, stage: str) -> None:
        if p.name in self.started:
            self.t.out(self.t.c("\n  [respons terputus; bagian parsial ini TIDAK disimpan]", "yellow"))
        elif self.t.tty:
            self.t.out("\r\033[K", end="")


def add_common_args(ap: argparse.ArgumentParser, use_defaults: bool = False) -> None:
    """Opsi yang sama untuk `magi` (GUI) dan `magi chat`. Default None agar opsi eksplisit mengalahkan konfigurasi
    tersimpan, dan konfigurasi tersimpan mengalahkan bawaan (CLI > berkas konfigurasi > bawaan)."""
    d = (lambda v: v) if use_defaults else (lambda v: None)
    ap.add_argument("--config", type=Path, help="berkas konfigurasi (default: lihat README)")
    ap.add_argument("--model", help="nama model Ollama (default: pilih dari yang terpasang)")
    ap.add_argument("--endpoint", default=d(DEFAULT_ENDPOINT), help=f"endpoint Ollama (default {DEFAULT_ENDPOINT})")
    ap.add_argument("--ctx", type=int, default=d(4096), help="ukuran konteks num_ctx (default 4096)")
    ap.add_argument("--num-predict", type=int, default=d(220), help="batas token output per respons (default 220)")
    ap.add_argument("--read-timeout", type=float, default=d(180.0), help="timeout baca stream, detik (default 180)")
    ap.add_argument("--no-think", action="store_true", help="kirim think=false (untuk model 'thinking' yang mendukungnya)")
    ap.add_argument("--db", type=Path, help="lokasi database SQLite (default: lihat README)")
    ap.add_argument("--personas", type=Path, help="file profil persona TOML")
    ap.add_argument("--info", action="store_true", help="tampilkan lokasi paket, profil persona, dan database yang aktif lalu keluar (tanpa Ollama)")
    ap.add_argument("--debug-payload", type=Path, metavar="FILE",
                    help="DEBUG: tambahkan setiap payload request model ke FILE (JSONL). Berisi PERCAKAPANMU secara utuh; "
                         "disimpan lokal saja. Default mati.")
    ap.add_argument("--version", action="version", version=f"magi {__version__}")


def build_parser() -> argparse.ArgumentParser:
    """Parser untuk `magi chat` (terminal)."""
    ap = argparse.ArgumentParser(prog="magi chat", description="MAGI di terminal: tiga persona AI berdiskusi (Ollama lokal).")
    add_common_args(ap)
    return ap


def build_gui_parser() -> argparse.ArgumentParser:
    """Parser untuk `magi` / `magi gui` (GUI eksperimental)."""
    ap = argparse.ArgumentParser(prog="magi", description="MAGI (GUI eksperimental v0.4). Gunakan `magi chat` untuk mode terminal.")
    add_common_args(ap)
    ap.add_argument("--port", type=int, help="port server lokal (default 8765; jika terpakai dicoba port berikutnya)")
    ap.add_argument("--no-browser", action="store_true", help="jangan membuka browser otomatis; cukup cetak alamat")
    ap.add_argument("--new-instance", action="store_true", help="jangan memakai ulang GUI yang sudah berjalan untuk database ini")
    return ap


def effective_config(args, term: Term | None = None, lan_endpoint_ok: bool = False) -> tuple[dict, dict, list[str], Path]:
    """Pengaturan efektif: opsi CLI > berkas konfigurasi > bawaan. Mengembalikan (efektif, isi berkas, catatan, lokasi berkas).
    lan_endpoint_ok: `magi chat --endpoint` boleh ke server lain secara sadar; berkas konfigurasi tetap hanya loopback."""
    cfg_path = args.config or cfgmod.config_path()
    file_cfg, notes = cfgmod.load(cfg_path)
    eff = {**cfgmod.DEFAULTS, **file_cfg}
    for key, val in (("model", args.model), ("endpoint", args.endpoint), ("num_ctx", args.ctx), ("num_predict", args.num_predict),
                     ("read_timeout", args.read_timeout), ("port", getattr(args, "port", None))):
        if val is not None:
            eff[key] = val.rstrip("/") if key == "endpoint" and lan_endpoint_ok and isinstance(val, str) and val else cfgmod.validate_value(key, val)
    if args.no_think:
        eff["no_think"] = True
    if lan_endpoint_ok and args.endpoint:
        cfgmod.validate_patch({}, {**eff, "endpoint": cfgmod.DEFAULTS["endpoint"]})
    else:
        cfgmod.validate_patch({}, eff)
    return eff, file_cfg, notes, cfg_path


def resolve_db(args, eff: dict) -> Path:
    return args.db or (Path(eff["db"]).expanduser() if eff.get("db") else default_db_path())


def pick_model(term: Term, models: list[str], requested: str | None, current: str | None = None) -> str | None:
    if requested and not current:
        if requested in models:
            return requested
        term.out(term.c(f"Model '{requested}' tidak ada di Ollama. Terpasang: {', '.join(models) or '(kosong)'}", "yellow"))
    elif len(models) == 1 and not current:
        return models[0]
    term.out("Model terpasang:")
    for i, m in enumerate(models, 1):
        term.out(f"  {i}. {m}" + ("  (aktif)" if m == current else ""))
    while True:
        try:
            ans = input("Pilih nomor/nama" + (" (Enter = tetap)" if current else "") + ": ").strip()
        except (EOFError, KeyboardInterrupt):
            term.out()
            return current
        if not ans and current:
            return current
        if ans.isdigit() and 1 <= int(ans) <= len(models):
            return models[int(ans) - 1]
        if ans in models:
            return ans
        term.out("Pilihan tidak valid.")


def short(text: str | None, n: int = 60) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


class App:
    def __init__(self, term: Term, store: Store, client: OllamaClient, personas: list[Persona], models: list[str], discussion: Discussion):
        self.t, self.store, self.client = term, store, client
        self.personas, self.models, self.d = personas, models, discussion
        self.session_id: int | None = None  # dibuat saat pesan pertama, agar tidak ada sesi kosong

    def color_of(self, name: str) -> str:
        return next((p.color for p in self.personas if p.name == name), "white")

    def handle_command(self, line: str) -> bool:
        """Mengembalikan False bila aplikasi harus keluar."""
        cmd, _, arg = line.partition(" ")
        arg = arg.strip()
        t = self.t
        if cmd == "/exit":
            return False
        if cmd == "/help":
            t.out(HELP)
        elif cmd == "/new":
            self.session_id = None
            t.out("Sesi baru dimulai (dibuat saat kamu mengirim pesan pertama). Sesi lama tetap tersimpan.")
        elif cmd == "/sessions":
            rows = self.store.list_sessions()
            if not rows:
                t.out("Belum ada sesi.")
            for r in rows:
                mark = "*" if r["id"] == self.session_id else " "
                t.out(f"{mark} #{r['id']}  {r['created_at']}  siklus={r['cycles']}  {short(r['first_message'])}")
        elif cmd == "/load":
            if not arg.isdigit() or not self.store.session_exists(int(arg)):
                t.out("Pakai: /load <id> (lihat /sessions).")
            else:
                self.session_id = int(arg)
                t.out(f"Sesi #{arg} dimuat. Lanjutkan dengan mengetik pesan.")
        elif cmd == "/history":
            self.show_history()
        elif cmd == "/personas":
            for p in self.personas:
                t.out(t.c(f"[{p.name}]", p.color, bold=True))
                t.out(f"  Nilai inti : {'; '.join(p.core_values)}")
                t.out(f"  Prioritas  : {'; '.join(p.priorities)}")
                t.out(f"  Gaya bicara: {p.speech_style}")
                t.out(f"  Kelemahan  : {p.weakness}")
                t.out(f"  Berubah pikiran bila: {p.change_mind_when}")
        elif cmd == "/model":
            t.out(f"Model aktif: {self.d.model}  (konteks {self.d.num_ctx}, num_predict {self.d.num_predict})")
            try:
                self.models = self.client.list_models()
            except OllamaError as e:
                t.out(t.c(str(e), "red"))
                return True
            if not self.models:
                t.out("Tidak ada model terpasang. Jalankan `ollama pull <model>` sendiri.")
            else:
                chosen = pick_model(t, self.models, None, current=self.d.model)
                if chosen and chosen != self.d.model:
                    self.d.model = chosen
                    t.out(f"Model diganti ke {chosen} (berlaku mulai siklus berikutnya; siklus lama tetap tercatat dengan modelnya).")
        elif cmd in ("/ingatan", "/fakta", "/catatan", "/lupakan", "/aktifkan", "/hapus-ingatan"):
            self.memory_command(cmd, arg)
        else:
            t.out(f"Perintah tidak dikenal: {cmd}. Ketik /help.")
        return True

    def memory_command(self, cmd: str, arg: str) -> None:
        """Pengelolaan ingatan minimal. Perubahan berlaku mulai siklus berikutnya dan tidak mengubah transkrip."""
        t, names = self.t, [p.name for p in self.personas]
        try:
            if cmd == "/ingatan":
                rows = self.store.list_memories()
                if not rows:
                    t.out("Belum ada ingatan. Tambah dengan /fakta atau /catatan.")
                for m in rows:
                    where = "semua sesi" if m.scope == "global" else f"sesi #{m.session_id}"
                    kind = "posisi otomatis" if m.auto else ("fakta" if m.kind == "fact" else "catatan")
                    flag = "" if m.status == M_ACTIVE else " [NONAKTIF]"
                    t.out(f"#{m.id} {kind} | {'Bersama' if m.owner == SHARED else m.owner} | {where}{flag}\n    {m.content}")
                return
            if cmd in ("/fakta", "/catatan"):
                owner = SHARED
                if cmd == "/catatan":
                    owner, _, arg = arg.partition(" ")
                    owner = owner.upper()
                scope_word, _, text = arg.strip().partition(" ")
                if scope_word not in ("sesi", "semua"):
                    raise ValueError("Pakai: /fakta <sesi|semua> <teks>  atau  /catatan <AGEN> <sesi|semua> <teks>")
                scope = "session" if scope_word == "sesi" else "global"
                kind = "fact" if cmd == "/fakta" else "note"
                text = memory.validate(kind, owner, scope, text, names)
                if scope == "session" and self.session_id is None:
                    raise ValueError("Lingkup sesi butuh sesi aktif: kirim pesan dulu, atau pakai 'semua'.")
                mid = self.store.add_memory(kind, owner, scope, self.session_id if scope == "session" else None, text, "user")
                t.out(f"Ingatan #{mid} disimpan (berlaku mulai siklus berikutnya).")
                if kind == "fact":
                    clash = memory.find_conflicts(text, self.store.list_memories(owner, M_ACTIVE), exclude_id=mid)
                    if clash:
                        t.out(t.c("Mungkin bertentangan dengan " + ", ".join(f"#{m.id}" for m in clash) + ". Nonaktifkan salah satu dengan /lupakan <id>.", "yellow"))
                return
            mid = int(arg) if arg.isdigit() else None
            if mid is None or self.store.get_memory(mid) is None:
                raise ValueError(f"Pakai: {cmd} <id> (lihat /ingatan).")
            if cmd == "/hapus-ingatan":
                self.store.delete_memory(mid)
                t.out(f"Ingatan #{mid} dihapus. Percakapan sumbernya tidak berubah.")
            else:
                self.store.update_memory(mid, status=M_SUPERSEDED if cmd == "/lupakan" else M_ACTIVE)
                t.out(f"Ingatan #{mid} {'dinonaktifkan' if cmd == '/lupakan' else 'diaktifkan'}.")
        except ValueError as e:
            t.out(t.c(str(e), "yellow"))

    def show_history(self) -> None:
        t = self.t
        if self.session_id is None:
            t.out("Sesi ini belum punya riwayat.")
            return
        for c in self.store.get_cycles(self.session_id):
            t.out(t.c(f"\n--- Siklus {c.seq} [{c.status}] model={c.model} ---", bold=True))
            t.out(f"Kamu: {c.user_message}")
            for r in c.responses:
                t.out(f"{t.c(f'[{r.agent}]', self.color_of(r.agent), bold=True)} (tahap {r.stage}{'' if r.status == 'complete' else ', ' + r.status.upper()}) {r.content}")
            if c.synthesis:
                tag = "" if c.synthesis.status == "complete" else f" ({c.synthesis.status.upper()}, bukan jawaban lengkap)"
                t.out(f"{t.c('[JAWABAN MAGI]', 'white', bold=True)}{tag} {c.synthesis.content}")
            if c.error:
                t.out(t.c(f"  catatan: {c.error}", "yellow"))

    def send(self, text: str) -> None:
        t = self.t
        if self.session_id is None:
            self.session_id = self.store.create_session()
        try:
            res = self.d.run_cycle(self.session_id, text)
        except PromptTooLong as e:
            t.out(t.c(str(e), "yellow"))
            return
        if res.status == COMPLETED:
            t.out(t.c("\nSiklus selesai. Balas untuk menantang argumen, atau tambahkan informasi. Ingat: tiap agen hanya persona AI, jawaban MAGI adalah sintesis model yang sama, dan kesepakatan mereka bukan bukti kebenaran.", "white"))
        elif res.status == STOPPED:
            t.out(t.c(
                "\nSiklus dihentikan. Respons yang belum lengkap tidak disimpan dan giliran berikutnya tidak dijalankan. "
                "Catatan: server Ollama mungkin belum langsung berhenti menghitung.", "yellow"))
        elif res.status == FAILED:
            t.out(t.c(f"\nSiklus GAGAL: {res.error}", "red"))
            t.out("Respons yang sudah lengkap tetap tersimpan (lihat /history; yang terpotong ditandai TRUNCATED). Jawaban MAGI hanya ada bila keenam respons lengkap dan tahap C berhasil. Siklus tidak diulang otomatis; kirim ulang pesanmu bila perlu.")

    def loop(self) -> None:
        t = self.t
        while True:
            try:
                line = input(t.c("\nkamu> ", bold=True)).strip()
            except EOFError:
                return
            except KeyboardInterrupt:
                t.out("\n(Ctrl+C: ketik /exit untuk keluar)")
                continue
            if not line:
                continue
            if line.startswith("/"):
                if not self.handle_command(line):
                    return
            else:
                self.send(line)


def show_info(term: Term, args, personas: list[Persona]) -> int:
    import hashlib
    import platform

    from . import prompts

    term.out(f"magi {__version__}  python {platform.python_version()}")
    term.out(f"paket dimuat dari : {Path(__file__).resolve().parent}")
    term.out(f"profil persona    : {describe_source(args.personas)}")
    term.out(f"MAGI_PERSONAS={os.environ.get('MAGI_PERSONAS') or '(kosong)'}  MAGI_DB={os.environ.get('MAGI_DB') or '(kosong)'}")
    term.out(f"database          : {args.db or default_db_path()}")
    term.out(f"endpoint          : {args.endpoint}")
    for p in personas:
        h = hashlib.sha256(prompts.system_prompt(p).encode()).hexdigest()[:10]
        term.out(f"  {p.name:7} focus={len(p.focus)} "
                 f"prompt_sistem~{prompts.estimate_tokens(prompts.system_prompt(p))}tok hash={h}")
    return 0


def make_payload_sink(term: Term, path: Path):
    """Menulis payload (JSONL, izin 0600 bila didukung). Gagal menulis tidak boleh menghentikan diskusi."""
    import json
    from datetime import datetime, timezone

    path = Path(path)
    term.out(term.c(
        f"DEBUG PAYLOAD AKTIF -> {path.resolve()}\n  File ini berisi percakapanmu dan semua prompt secara utuh, disimpan lokal "
        "saja (tidak dikirim ke mana pun). Hapus bila tidak diperlukan; jangan dibagikan atau di-commit.", "yellow"))
    state = {"ok": True}

    def sink(payload: dict) -> None:
        if not state["ok"]:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), **payload}, ensure_ascii=False) + "\n")
        except OSError as e:
            state["ok"] = False
            term.out(term.c(f"Debug payload dimatikan: tidak bisa menulis {path} ({e}).", "red"))

    return sink


def chat_main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    term = Term()
    try:
        eff, _, notes, _ = effective_config(args, term, lan_endpoint_ok=True)
        personas = load_personas(args.personas)
        client = OllamaClient(eff["endpoint"], read_timeout=eff["read_timeout"])
    except (cfgmod.ConfigError, PersonaError, ValueError) as e:
        term.out(term.c(f"Konfigurasi bermasalah: {e}", "red"))
        return 2
    for n in notes:
        term.out(term.c(n, "yellow"))
    args.endpoint, db_path = eff["endpoint"], resolve_db(args, eff)
    args.db = db_path

    if args.info:
        return show_info(term, args, personas)
    running = instance.find_running(db_path)
    if running:  # dua proses pada satu database akan saling menandai siklus 'running' sebagai terinterupsi
        term.out(term.c(f"GUI MAGI (pid {running['pid']}) sedang memakai database ini. Tutup GUI dulu, atau pakai --db lain.", "red"))
        return 1
    term.out(term.c("MAGI", bold=True) + f" v{__version__}  -  " + "  ".join(term.c(f"[{p.name}]", p.color, bold=True) for p in personas))
    try:
        models = client.list_models()
    except OllamaUnavailable as e:
        term.out(term.c(str(e), "red"))
        term.out("Langkah: 1) pasang Ollama dari https://ollama.com  2) jalankan `ollama serve`  3) coba lagi.")
        return 1
    except OllamaError as e:
        term.out(term.c(str(e), "red"))
        return 1
    if not models:
        term.out(term.c("Ollama aktif, tetapi belum ada model terpasang.", "red"))
        term.out("Pasang sendiri model ~3B Q4 lewat `ollama pull <nama-model>` lalu jalankan MAGI lagi. MAGI tidak mengunduh model otomatis.")
        return 1
    model = pick_model(term, models, eff["model"])
    if not model:
        return 1

    store = Store(db_path)
    if store.interrupted_on_open:
        term.out(term.c(f"{store.interrupted_on_open} siklus dari sesi sebelumnya ditandai 'interrupted' (aplikasi ditutup saat berjalan).", "yellow"))
    sink = None
    if args.debug_payload:
        sink = make_payload_sink(term, args.debug_payload)
    d = Discussion(store, client, personas, model, num_ctx=eff["num_ctx"], num_predict=eff["num_predict"],
                   think=False if eff["no_think"] else None, observer=TerminalObserver(term), payload_sink=sink)
    term.out(f"Model: {model} | konteks: {eff['num_ctx']} | database: {db_path}")
    term.out("Ketik pesan untuk memulai, atau /help. Semua inference berjalan lokal dan berurutan.")
    try:
        App(term, store, client, personas, models, d).loop()
    finally:
        store.close()
    term.out("Sampai jumpa.")
    return 0


def gui_main(argv: list[str]) -> int:
    from .gui.core import AppCore
    from .gui.server import GuiServer

    args = build_gui_parser().parse_args(argv)
    term = Term()
    try:  # urutan prioritas: opsi CLI > berkas konfigurasi > bawaan
        eff, file_cfg, notes, cfg_path = effective_config(args, term)
        personas = load_personas(args.personas)
    except (cfgmod.ConfigError, PersonaError) as e:
        term.out(term.c(f"Konfigurasi bermasalah: {e}", "red"))
        return 2
    if args.info:
        args.endpoint = eff["endpoint"]
        term.out(f"konfigurasi GUI   : {cfg_path}")
        args.db = resolve_db(args, eff)
        return show_info(term, args, personas)

    db_path = resolve_db(args, eff)
    if not args.new_instance:
        running = instance.find_running(db_path)
        if running:  # instans MAGI yang sama (identitas terverifikasi) sudah berjalan: pakai itu, jangan buka yang kedua
            term.out(term.c("MAGI", bold=True) + f" sudah berjalan (pid {running['pid']}, database sama). Memakai instans itu.")
            term.out(f"Alamat   : {running['url']}")
            if not args.no_browser:
                try:
                    import webbrowser
                    webbrowser.open(running["url"])
                except Exception:
                    term.out("(browser tidak bisa dibuka otomatis; buka alamat di atas secara manual)")
            return 0
    store = Store(db_path)
    sink = make_payload_sink(term, args.debug_payload) if args.debug_payload else None
    core = AppCore(store, personas, eff, file_config=file_cfg, config_file=cfg_path, db_path=db_path, payload_sink=sink, notes=notes)
    server = None
    base = eff["port"]
    for port in ([0] if base == 0 else range(base, base + 20)):
        try:
            server = GuiServer("127.0.0.1", port, core)
            break
        except OSError:
            continue
    if server is None:
        term.out(term.c(f"Tidak ada port kosong di {base}-{base + 19}. Coba `magi --port <nomor>`.", "red"))
        store.close()
        return 1
    try:
        instance.write(db_path, server.port, server.token, __version__)
    except OSError as e:
        term.out(term.c(f"Catatan instans tidak bisa ditulis ({e}); `magi` kedua tidak akan mengenali instans ini.", "yellow"))
    term.out(term.c("MAGI", bold=True) + f" v{__version__}  GUI EKSPERIMENTAL")
    term.out(f"Alamat   : {server.url()}")
    term.out("           (alamat memuat token akses acak untuk proses server ini; hanya localhost)")
    term.out(f"Database : {db_path}")
    term.out("Mode terminal: `magi chat`. Tekan Ctrl+C di sini untuk menghentikan server.")
    if not args.no_browser:
        try:
            import webbrowser
            webbrowser.open(server.url())
        except Exception:
            term.out("(browser tidak bisa dibuka otomatis; buka alamat di atas secara manual)")
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        term.out("\nMenghentikan server…")
    finally:
        core.shutdown()
        server.server_close()
        instance.remove(db_path)
        store.close()
    return 0


LAUNCHER_MARK = "# Dibuat oleh `magi install-launcher`"


def install_launcher(argv: list[str]) -> int:
    """Menulis peluncur kecil (tanpa aktivasi venv). Tidak mengubah PATH, profil shell, atau berkas lain."""
    import shlex
    import stat

    ap = argparse.ArgumentParser(prog="magi install-launcher", description="Pasang perintah `magi` yang memakai Python ini, tanpa mengaktifkan venv.")
    ap.add_argument("--dir", type=Path, help="folder tujuan (default ~/.local/bin)")
    ap.add_argument("--force", action="store_true", help="ganti peluncur MAGI lama (berkas lain tidak pernah ditimpa)")
    args = ap.parse_args(argv)
    term = Term()
    if sys.platform == "win32":
        term.out("Di Windows pakai bin\\magi.cmd atau bin\\magi.ps1 (lihat README).")
        return 2
    target_dir = (args.dir or Path.home() / ".local" / "bin").expanduser()
    dest = target_dir / "magi"
    if dest.exists() or dest.is_symlink():
        try:
            ours = LAUNCHER_MARK in dest.read_text(encoding="utf-8") if dest.is_file() and not dest.is_symlink() else False
        except (OSError, UnicodeDecodeError):
            ours = False
        if not ours:
            term.out(term.c(f"{dest} sudah ada dan bukan peluncur MAGI; tidak ditimpa. Pindahkan atau hapus sendiri bila memang ingin menggantinya.", "yellow"))
            return 1
        if not args.force:
            term.out(f"Peluncur MAGI sudah ada di {dest}. Pakai --force untuk menggantinya.")
            return 1
    target_dir.mkdir(parents=True, exist_ok=True)
    dest.write_text(f"#!/bin/sh\n{LAUNCHER_MARK}; memakai Python tempat MAGI terpasang.\nexec {shlex.quote(sys.executable)} -m magi \"$@\"\n", encoding="utf-8")
    dest.chmod(dest.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    term.out(f"Peluncur dipasang: {dest}")
    if str(target_dir) not in os.environ.get("PATH", "").split(os.pathsep):
        term.out(term.c(f"{target_dir} belum ada di PATH. MAGI tidak mengubah PATH; tambahkan sendiri bila mau, mis. di ~/.bashrc:\n  export PATH=\"{target_dir}:$PATH\"", "yellow"))
    return 0


def main(argv: list[str] | None = None) -> int:
    """`magi` (atau `magi gui`) membuka GUI; `magi chat` membuka terminal; `magi install-launcher` memasang perintah `magi`."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "chat":
        return chat_main(argv[1:])
    if argv and argv[0] == "install-launcher":
        return install_launcher(argv[1:])
    if argv and argv[0] == "gui":
        argv = argv[1:]
    return gui_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
