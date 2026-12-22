"""AppCore: penghubung GUI <-> Discussion (CENTRAL DOGMA) / Store (TERMINAL DOGMA). Tanpa HTTP.

Aturan: teks keluaran model tidak pernah diubah di sini; hanya diteruskan apa adanya.
Satu siklus aktif pada satu waktu. Pembatalan kooperatif lewat Event + pemutusan koneksi Ollama.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from .. import config as cfg
from .. import memory as mem
from ..discussion import Discussion, Observer, PromptTooLong
from ..ollama import OllamaClient, OllamaError
from ..personas import Persona
from ..store import M_ACTIVE, M_SUPERSEDED, SHARED, Memory, Store

EVENT_PAGE = 500


class Busy(Exception):
    """Sudah ada siklus berjalan."""


class Invalid(Exception):
    """Permintaan tidak valid; pesan aman ditampilkan."""


class NotFound(Exception):
    pass


@dataclass
class Run:
    id: int
    session_id: int
    user_text: str
    cancel: threading.Event = field(default_factory=threading.Event)
    cond: threading.Condition = field(default_factory=threading.Condition)
    events: list = field(default_factory=list)
    done: bool = False
    status: str = "running"

    def push(self, typ: str, **fields) -> None:
        with self.cond:
            self.events.append({"i": len(self.events), "t": typ, **fields})
            self.cond.notify_all()


class GuiObserver(Observer):
    def __init__(self, run: Run):
        self.run, self.stage_now = run, None

    def stage(self, stage):
        self.stage_now = stage
        self.run.push("stage", stage=stage)

    def agent_start(self, persona, stage):
        self.run.push("agent_start", agent=persona.name, stage=stage)

    def token(self, persona, text):
        self.run.push("token", agent=persona.name, stage=self.stage_now, text=text)

    def agent_done(self, persona, stage, text):
        self.run.push("agent_done", agent=persona.name, stage=stage)

    def agent_truncated(self, persona, stage, text):
        self.run.push("agent_truncated", agent=persona.name, stage=stage)

    def agent_abort(self, persona, stage):
        self.run.push("agent_abort", agent=persona.name, stage=stage)


def cycle_dict(c) -> dict:
    s = c.synthesis
    return {
        "id": c.id, "seq": c.seq, "user": c.user_message, "model": c.model, "status": c.status, "error": c.error,
        "started_at": c.started_at, "has_synthesis": c.has_synth,
        "responses": [{"agent": r.agent, "stage": r.stage, "position": r.position, "status": r.status, "text": r.content,
                       "memory_ids": r.memory_ids} for r in c.responses],
        # None = siklus lama (sebelum v0.4) atau tahap C belum/tidak berhasil dijalankan
        "synthesis": {"text": s.content, "status": s.status, "memory_ids": c.memory_ids.get(("MAGI", "C"), [])} if s else None,
    }


def source_text(m: Memory, index: dict) -> str:
    """Asal ingatan dalam kalimat biasa."""
    if not m.source_ref:
        return "ditambahkan manual"
    parts = m.source_ref.split(":")  # cycle:<id>:<bagian>[:<agen>]
    try:
        sess, seq = index.get(int(parts[1]), (None, None))
    except (IndexError, ValueError):
        return "sumber tidak dikenal"
    where = f"sesi #{sess}, siklus {seq}" if sess else "siklus yang tidak ada lagi"
    if parts[2:3] == ["user"]:
        return f"dari pesanmu ({where})"
    if parts[2:3] == ["C"]:
        return f"dari Jawaban MAGI ({where})"
    stage, agent = parts[2] if len(parts) > 2 else "?", parts[3] if len(parts) > 3 else "?"
    kind = "posisi yang pernah dihasilkan" if m.auto else "kutipan respons"
    return f"{kind}: {agent}, tahap {stage} ({where})"


def memory_dict(m: Memory, index: dict | None = None, conflicts: list | None = None) -> dict:
    return {"id": m.id, "kind": m.kind, "owner": m.owner, "scope": m.scope, "session_id": m.session_id, "content": m.content,
            "source_kind": m.source_kind, "source_ref": m.source_ref, "auto": m.auto, "status": m.status,
            "created_at": m.created_at, "updated_at": m.updated_at,
            "source_text": source_text(m, index or {}), "conflicts": conflicts or []}


class AppCore:
    def __init__(self, store: Store, personas: list[Persona], settings: dict, *, client_factory=OllamaClient,
                 file_config: dict | None = None, config_file=None, db_path=None, payload_sink=None, notes: list | None = None):
        self.store, self.personas = store, personas
        self.settings = {**cfg.DEFAULTS, **settings}
        self.file_config = dict(file_config or {})
        self.config_file, self.db_path, self.payload_sink = config_file, str(db_path) if db_path else None, payload_sink
        self.notes = list(notes or [])
        self.client_factory = client_factory
        self.client = client_factory(self.settings["endpoint"], self.settings["read_timeout"])
        self.session_id: int | None = None  # dibuat saat pesan pertama (seperti terminal)
        self.run: Run | None = None
        self._next_run = 1
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._ollama: dict = {"checked": False}

    # ---------- baca
    def _running(self) -> bool:
        return self.run is not None and not self.run.done

    def persona_info(self) -> list[dict]:
        return [{"name": p.name, "color": p.color, "focus": list(p.focus), "core_values": list(p.core_values),
                 "priorities": list(p.priorities), "speech_style": p.speech_style, "weakness": p.weakness,
                 "change_mind_when": p.change_mind_when} for p in self.personas]

    def sessions(self) -> list[dict]:
        return [{**s, "current": s["id"] == self.session_id} for s in self.store.list_sessions()]

    def history(self, session_id: int) -> list[dict]:
        if not self.store.session_exists(session_id):
            raise NotFound("Sesi tidak ditemukan.")
        return [cycle_dict(c) for c in self.store.get_cycles(session_id)]

    def identity(self) -> dict:
        """Identitas instans untuk verifikasi pemakaian ulang (lihat instance.py). Tanpa data percakapan."""
        import os

        from .. import __version__
        from ..instance import norm_db

        return {"app": "magi", "pid": os.getpid(), "version": __version__, "db": norm_db(self.db_path) if self.db_path else None}

    def state(self) -> dict:
        with self._lock:
            r = self.run
            active = {"run_id": r.id, "session_id": r.session_id, "user": r.user_text} if r and not r.done else None
            last = {"run_id": r.id, "status": r.status} if r and r.done else None
            sid = self.session_id
            return {
                "experimental": True,
                "personas": self.persona_info(),
                "settings": dict(self.settings),
                "model": self.settings["model"],
                "ollama": dict(self._ollama),
                "session_id": sid,
                "cycles": self.history(sid) if sid is not None else [],
                "sessions": self.sessions(),
                "active": active,
                "last_run": last,
                "db_path": self.db_path,
                "config_path": str(self.config_file) if self.config_file else None,
                "interrupted_on_open": getattr(self.store, "interrupted_on_open", 0),
                "notes": self.notes,
            }

    # ---------- Ollama / model / pengaturan
    def ollama_status(self) -> dict:
        try:
            models = self.client.list_models()
        except OllamaError as e:
            with self._lock:
                self._ollama = {"checked": True, "ok": False, "error": str(e), "models": []}
            return self._ollama
        with self._lock:
            model = self.settings["model"]
            if not model and len(models) == 1:
                self.settings["model"] = model = models[0]  # hanya satu model: dipakai (tidak disimpan ke berkas)
            self._ollama = {"checked": True, "ok": True, "models": models, "model_ok": model in models if model else False,
                            "need_choice": not model and len(models) > 1, "none_installed": not models}
            return self._ollama

    def set_model(self, name: str) -> dict:
        with self._lock:
            if self._running():
                raise Busy("Tunggu siklus selesai atau hentikan dulu sebelum mengganti model.")
        try:
            name = cfg.validate_value("model", name)
        except cfg.ConfigError as e:
            raise Invalid(str(e)) from e
        st = self.ollama_status()
        if not st.get("ok"):
            raise Invalid("Ollama tidak aktif; model tidak bisa dipilih. " + st.get("error", ""))
        if name not in st["models"]:
            raise Invalid(f"Model '{name}' tidak terpasang di Ollama.")
        with self._lock:
            self.settings["model"] = name
            self.file_config["model"] = name
            self._save()
        return self.ollama_status()

    def update_settings(self, patch: dict) -> dict:
        with self._lock:
            if self._running():
                raise Busy("Pengaturan tidak bisa diubah saat siklus berjalan.")
            try:
                clean = cfg.validate_patch(patch, self.settings)
            except cfg.ConfigError as e:
                raise Invalid(str(e)) from e
            clean.pop("model", None)  # model diganti lewat set_model
            clean.pop("db", None)  # lokasi database tidak diubah dari halaman web
            if not clean:
                return dict(self.settings)
            if "endpoint" in clean or "read_timeout" in clean:
                self.client = self.client_factory(clean.get("endpoint", self.settings["endpoint"]),
                                                  clean.get("read_timeout", self.settings["read_timeout"]))
            self.settings.update(clean)
            self.file_config.update(clean)
            self._save()
            return dict(self.settings)

    def _save(self) -> None:
        if self.config_file is not None:
            try:
                cfg.save(self.file_config, self.config_file)
            except OSError as e:
                self.notes.append(f"Konfigurasi tidak bisa disimpan: {e}")

    # ---------- sesi (TERMINAL DOGMA)
    def new_session(self) -> None:
        with self._lock:
            if self._running():
                raise Busy("Siklus sedang berjalan.")
            self.session_id = None

    def load_session(self, session_id: int) -> list[dict]:
        with self._lock:
            if self._running():
                raise Busy("Siklus sedang berjalan.")
            if not isinstance(session_id, int) or isinstance(session_id, bool) or not self.store.session_exists(session_id):
                raise NotFound("Sesi tidak ditemukan.")
            self.session_id = session_id
            return self.history(session_id)

    # ---------- ingatan (TERMINAL DOGMA). Perubahan berlaku mulai siklus berikutnya; transkrip tidak pernah diubah.
    def memories(self, owner: str | None = None, status: str | None = None) -> list[dict]:
        if owner is not None and owner != SHARED and owner not in [p.name for p in self.personas]:
            raise Invalid("Pemilik tidak dikenal.")
        if status is not None and status not in (M_ACTIVE, M_SUPERSEDED):
            raise Invalid("Status tidak dikenal.")
        rows, index = self.store.list_memories(owner, status), self.store.cycle_index()
        active = [m for m in self.store.list_memories(status=M_ACTIVE) if m.kind == "fact"]
        out = []
        for m in rows:  # konflik hanya antar fakta aktif milik pemilik yang sama; perkiraan kasar
            c = [x.id for x in mem.find_conflicts(m.content, [x for x in active if x.owner == m.owner], exclude_id=m.id)] if m.status == M_ACTIVE and m.kind == "fact" else []
            out.append(memory_dict(m, index, c))
        return out

    def _source(self, data: dict) -> tuple[str, str | None, int | None]:
        """(source_kind, source_ref, session_id_dari_sumber). Hanya merujuk siklus yang benar-benar ada."""
        cid = data.get("source_cycle")
        if cid is None:
            return "user", None, None
        part = data.get("source_part")
        names = [p.name for p in self.personas]
        ok = part in ("user", "C") or (isinstance(part, str) and part[:2] in ("A:", "B:") and part[2:] in names)
        if isinstance(cid, bool) or not isinstance(cid, int) or not ok:
            raise Invalid("Sumber tidak valid.")
        sess = self.store.cycle_session(cid)
        if sess is None:
            raise Invalid("Siklus sumber tidak ditemukan.")
        return {"user": "message", "C": "synthesis"}.get(part, "response"), f"cycle:{cid}:{part}", sess

    def _conflicts(self, m: Memory) -> list[dict]:
        if m.kind != "fact":
            return []
        same = [x for x in self.store.list_memories(status=M_ACTIVE) if x.owner == m.owner]
        return [memory_dict(x, self.store.cycle_index()) for x in mem.find_conflicts(m.content, same, exclude_id=m.id)]

    def memory_add(self, data: dict) -> dict:
        names = [p.name for p in self.personas]
        try:
            content = mem.validate(data.get("kind"), data.get("owner"), data.get("scope"), data.get("content"), names)
        except ValueError as e:
            raise Invalid(str(e)) from e
        skind, sref, src_session = self._source(data)
        if skind in ("response", "synthesis") and data["kind"] == "fact":
            raise Invalid("Klaim agen tidak disimpan sebagai fakta pengguna. Simpan sebagai catatan, atau tulis fakta itu sendiri lewat Tambah ingatan.")
        with self._lock:
            sid = None
            if data["scope"] == "session":
                sid = src_session if src_session is not None else self.session_id
                if sid is None:
                    raise Invalid("Ingatan lingkup sesi butuh sesi aktif. Kirim pesan dulu, atau pilih lingkup lintas sesi.")
            mid = self.store.add_memory(data["kind"], data["owner"], data["scope"], sid, content, skind, sref)
            m = self.store.get_memory(mid)
        return {"memory": memory_dict(m, self.store.cycle_index()), "conflicts": self._conflicts(m)}

    def memory_update(self, memory_id, data: dict) -> dict:
        m = self.store.get_memory(memory_id) if isinstance(memory_id, int) and not isinstance(memory_id, bool) else None
        if m is None:
            raise NotFound("Ingatan tidak ditemukan.")
        names = [p.name for p in self.personas]
        content = data.get("content")
        owner, scope = data.get("owner", m.owner), data.get("scope", m.scope)
        status = data.get("status")
        if status is not None and status not in (M_ACTIVE, M_SUPERSEDED):
            raise Invalid("Status harus 'active' atau 'superseded'.")
        try:
            clean = mem.validate(m.kind, owner, scope, content if content is not None else m.content, names)
        except ValueError as e:
            raise Invalid(str(e)) from e
        sid = None
        if scope == "session" and m.scope != "session":
            sid = self.session_id
            if sid is None:
                raise Invalid("Ubah ke lingkup sesi butuh sesi aktif.")
        self.store.update_memory(m.id, content=clean if content is not None else None, scope=scope if scope != m.scope else None,
                                 session_id=sid, owner=owner if owner != m.owner else None, status=status)
        m2 = self.store.get_memory(m.id)
        return {"memory": memory_dict(m2, self.store.cycle_index()), "conflicts": self._conflicts(m2) if m2.status == M_ACTIVE else []}

    def memory_delete(self, memory_id) -> dict:
        if isinstance(memory_id, bool) or not isinstance(memory_id, int) or not self.store.delete_memory(memory_id):
            raise NotFound("Ingatan tidak ditemukan.")
        return {"ok": True, "note": "Ingatan dihapus. Percakapan sumbernya tidak berubah."}

    # ---------- siklus (CENTRAL DOGMA)
    def send(self, text) -> dict:
        if not isinstance(text, str):
            raise Invalid("Pesan harus berupa teks.")
        text = text.strip()
        if not text:
            raise Invalid("Pesan kosong.")
        with self._lock:
            if self._running():
                raise Busy("Satu siklus sedang berjalan. Tunggu selesai atau tekan Berhenti.")
            if not self.settings["model"]:
                raise Invalid("Belum ada model dipilih. Buka Model dan pilih salah satu.")
            run = Run(self._next_run, -1, text)
            d = Discussion(self.store, self.client, self.personas, self.settings["model"], num_ctx=self.settings["num_ctx"],
                           num_predict=self.settings["num_predict"], think=False if self.settings["no_think"] else None,
                           observer=GuiObserver(run), payload_sink=self.payload_sink, cancel=run.cancel)  # sintesis + ingatan aktif
            try:
                d.check_fits(text)
            except PromptTooLong as e:
                raise Invalid(str(e)) from e
            if self.session_id is None:
                self.session_id = self.store.create_session()
            run.session_id = self.session_id
            self._next_run += 1
            self.run = run
            run.push("run_start", user=text, session_id=run.session_id, model=self.settings["model"])
            self._thread = threading.Thread(target=self._work, args=(run, d, text), name=f"magi-run-{run.id}", daemon=True)
            self._thread.start()
            return {"run_id": run.id, "session_id": run.session_id}

    def _work(self, run: Run, d: Discussion, text: str) -> None:
        try:
            res = d.run_cycle(run.session_id, text)
            run.status = res.status
            run.push("run_end", status=res.status, error=res.error, cycle_id=res.cycle_id, seq=res.seq)
        except Exception as e:  # run_cycle sudah menandai siklus 'failed' di database
            run.status = "failed"
            run.push("run_end", status="failed", error=f"Kesalahan internal: {type(e).__name__}", cycle_id=None, seq=None)
        finally:
            with run.cond:
                run.done = True
                run.cond.notify_all()

    def cancel(self) -> bool:
        with self._lock:
            r = self.run
        if r is None or r.done:
            return False
        r.cancel.set()
        abort = getattr(self.client, "abort_active", None)
        if abort:
            abort()  # memutus bacaan yang sedang menunggu token; Ollama mungkin masih menghitung sesaat
        return True

    def events(self, run_id: int, after: int, wait: float) -> dict:
        r = self.run
        if r is None or r.id != run_id:
            return {"gone": True, "events": [], "next": after, "done": True}
        with r.cond:
            if len(r.events) <= after and not r.done:
                r.cond.wait(timeout=max(0.0, min(wait, 20.0)))
        time.sleep(0.03)  # menggabungkan token yang datang berdekatan
        with r.cond:
            evs = r.events[after:after + EVENT_PAGE]
            nxt = after + len(evs)
            return {"gone": False, "events": evs, "next": nxt, "done": r.done and nxt >= len(r.events), "status": r.status}

    def shutdown(self, timeout: float = 5.0) -> None:
        self.cancel()
        t = self._thread
        if t is not None:
            t.join(timeout)
