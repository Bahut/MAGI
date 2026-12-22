"""Penyimpanan SQLite lokal: sesi, siklus, dan respons lengkap agen."""

from __future__ import annotations

import functools
import os
import sqlite3
import sys
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

RUNNING, COMPLETED, FAILED, STOPPED, INTERRUPTED = "running", "completed", "failed", "stopped", "interrupted"
STAGE_A, STAGE_B, STAGE_C = "A", "B", "C"  # C = jawaban akhir MAGI (sintesis), bukan respons persona
R_COMPLETE, R_TRUNCATED = "complete", "truncated"
M_ACTIVE, M_SUPERSEDED = "active", "superseded"
SHARED = "shared"  # pemilik ingatan bersama; selain itu nama persona

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cycles(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id INTEGER NOT NULL REFERENCES sessions(id),
  seq INTEGER NOT NULL,
  user_message TEXT NOT NULL,
  model TEXT NOT NULL,
  status TEXT NOT NULL,
  error TEXT,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  UNIQUE(session_id, seq)
);
CREATE TABLE IF NOT EXISTS responses(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cycle_id INTEGER NOT NULL REFERENCES cycles(id),
  agent TEXT NOT NULL,
  stage TEXT NOT NULL,
  position INTEGER NOT NULL,
  content TEXT NOT NULL,
  created_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'complete'
);
-- v0.4 (semua CREATE IF NOT EXISTS: database lama otomatis mendapat tabel baru, data lama tidak disentuh)
CREATE TABLE IF NOT EXISTS syntheses(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cycle_id INTEGER NOT NULL UNIQUE REFERENCES cycles(id),
  content TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'complete',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memories(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL,          -- fact | note
  owner TEXT NOT NULL,         -- 'shared' atau nama persona
  scope TEXT NOT NULL,         -- session | global
  session_id INTEGER REFERENCES sessions(id),
  content TEXT NOT NULL,
  source_kind TEXT NOT NULL,   -- user | message | response | synthesis
  source_ref TEXT,
  auto INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'active',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memory_use(
  cycle_id INTEGER NOT NULL,
  agent TEXT NOT NULL,
  stage TEXT NOT NULL,
  memory_id INTEGER NOT NULL
);
"""


def default_db_path() -> Path:
    env = os.environ.get("MAGI_DB")
    if env:
        return Path(env)
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "magi" / "magi.db"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Response:
    agent: str
    stage: str
    position: int
    content: str
    status: str = R_COMPLETE
    memory_ids: list[int] = field(default_factory=list)  # ingatan yang dikirim bersama prompt respons ini


@dataclass
class Synthesis:
    content: str
    status: str  # complete | truncated
    created_at: str


@dataclass
class Memory:
    id: int
    kind: str
    owner: str
    scope: str
    session_id: int | None
    content: str
    source_kind: str
    source_ref: str | None
    auto: bool
    status: str
    created_at: str
    updated_at: str


MEMORY_COLS = "id, kind, owner, scope, session_id, content, source_kind, source_ref, auto, status, created_at, updated_at"


def _memory(r) -> Memory:
    return Memory(*r[:8], bool(r[8]), *r[9:])


@dataclass
class Cycle:
    id: int
    session_id: int
    seq: int
    user_message: str
    model: str
    status: str
    error: str | None
    started_at: str
    responses: list[Response] = field(default_factory=list)
    synthesis: Synthesis | None = None
    memory_ids: dict = field(default_factory=dict)  # (agen, tahap) -> daftar id ingatan
    has_synth: bool = False  # siklus ini direncanakan 7 panggilan (dengan jawaban akhir)

    def get(self, agent: str, stage: str) -> str | None:
        """Isi respons LENGKAP saja. Respons terpotong tidak pernah dipakai sebagai pendapat."""
        for r in self.responses:
            if r.agent == agent and r.stage == stage and r.status == R_COMPLETE:
                return r.content
        return None


def _locked(fn):
    @functools.wraps(fn)
    def wrapper(self, *a, **k):
        with self._lock:
            return fn(self, *a, **k)

    return wrapper


class Store:
    """Satu koneksi SQLite, aman dipakai dari beberapa thread (GUI) lewat satu kunci."""

    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        # Migrasi database lama: kolom status ditambahkan; baris lama dianggap 'complete'
        # (versi lama tidak membedakan respons terpotong).
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(responses)")}
        if "status" not in cols:
            self.db.execute("ALTER TABLE responses ADD COLUMN status TEXT NOT NULL DEFAULT 'complete'")
        # v0.4: apakah siklus direncanakan dengan tahap C (7 panggilan). Siklus lama = 0 (6 panggilan).
        if "has_synth" not in {r[1] for r in self.db.execute("PRAGMA table_info(cycles)")}:
            self.db.execute("ALTER TABLE cycles ADD COLUMN has_synth INTEGER NOT NULL DEFAULT 0")
        # Siklus 'running' dari proses yang sudah mati tidak boleh menggantung.
        # (Asumsi: satu proses MAGI per database pada satu waktu.)
        cur = self.db.execute(
            "UPDATE cycles SET status=?, finished_at=?, error=? WHERE status=?",
            (INTERRUPTED, _now(), "Aplikasi ditutup saat siklus berjalan.", RUNNING),
        )
        self.interrupted_on_open = cur.rowcount
        self.db.commit()

    @_locked
    def close(self) -> None:
        self.db.close()

    # --- sesi
    @_locked
    def create_session(self) -> int:
        cur = self.db.execute("INSERT INTO sessions(created_at) VALUES (?)", (_now(),))
        self.db.commit()
        return cur.lastrowid

    @_locked
    def session_exists(self, session_id: int) -> bool:
        return self.db.execute("SELECT 1 FROM sessions WHERE id=?", (session_id,)).fetchone() is not None

    @_locked
    def list_sessions(self) -> list[dict]:
        rows = self.db.execute(
            """SELECT s.id, s.created_at, COUNT(c.id),
                      (SELECT user_message FROM cycles WHERE session_id=s.id ORDER BY seq LIMIT 1)
               FROM sessions s LEFT JOIN cycles c ON c.session_id=s.id
               GROUP BY s.id ORDER BY s.id DESC"""
        ).fetchall()
        return [{"id": r[0], "created_at": r[1], "cycles": r[2], "first_message": r[3]} for r in rows]

    @_locked
    def cycle_session(self, cycle_id: int) -> int | None:
        r = self.db.execute("SELECT session_id FROM cycles WHERE id=?", (cycle_id,)).fetchone()
        return r[0] if r else None

    @_locked
    def cycle_index(self) -> dict[int, tuple[int, int]]:
        """id siklus -> (id sesi, nomor urut). Untuk menampilkan sumber ingatan."""
        return {r[0]: (r[1], r[2]) for r in self.db.execute("SELECT id, session_id, seq FROM cycles")}

    # --- siklus
    @_locked
    def start_cycle(self, session_id: int, user_message: str, model: str, synth: bool = False) -> tuple[int, int]:
        seq = (self.db.execute("SELECT COALESCE(MAX(seq),0) FROM cycles WHERE session_id=?", (session_id,)).fetchone()[0]) + 1
        cur = self.db.execute(
            "INSERT INTO cycles(session_id, seq, user_message, model, status, started_at, has_synth) VALUES (?,?,?,?,?,?,?)",
            (session_id, seq, user_message, model, RUNNING, _now(), int(synth)),
        )
        self.db.commit()
        return cur.lastrowid, seq

    @_locked
    def finish_cycle(self, cycle_id: int, status: str, error: str | None = None) -> None:
        self.db.execute("UPDATE cycles SET status=?, error=?, finished_at=? WHERE id=?", (status, error, _now(), cycle_id))
        self.db.commit()

    @_locked
    def add_response(
        self, cycle_id: int, agent: str, stage: str, position: int, content: str, status: str = R_COMPLETE
    ) -> None:
        """Respons selesai normal ('complete') atau terpotong batas output ('truncated', hanya untuk
        pemeriksaan). Stream yang putus/dibatalkan tidak pernah disimpan."""
        self.db.execute(
            "INSERT INTO responses(cycle_id, agent, stage, position, content, created_at, status) VALUES (?,?,?,?,?,?,?)",
            (cycle_id, agent, stage, position, content, _now(), status),
        )
        self.db.commit()

    @_locked
    def get_cycles(self, session_id: int) -> list[Cycle]:
        cycles = [
            Cycle(*r[:8], has_synth=bool(r[8]))
            for r in self.db.execute(
                "SELECT id, session_id, seq, user_message, model, status, error, started_at, has_synth "
                "FROM cycles WHERE session_id=? ORDER BY seq",
                (session_id,),
            )
        ]
        by_id = {c.id: c for c in cycles}
        for cid, agent, stage, pos, content, status in self.db.execute(
            "SELECT r.cycle_id, r.agent, r.stage, r.position, r.content, r.status FROM responses r "
            "JOIN cycles c ON c.id=r.cycle_id WHERE c.session_id=? ORDER BY r.position",
            (session_id,),
        ):
            by_id[cid].responses.append(Response(agent, stage, pos, content, status))
        for cid, content, status, created in self.db.execute(
            "SELECT y.cycle_id, y.content, y.status, y.created_at FROM syntheses y JOIN cycles c ON c.id=y.cycle_id WHERE c.session_id=?",
            (session_id,),
        ):
            by_id[cid].synthesis = Synthesis(content, status, created)
        for cid, agent, stage, mid in self.db.execute(
            "SELECT u.cycle_id, u.agent, u.stage, u.memory_id FROM memory_use u JOIN cycles c ON c.id=u.cycle_id "
            "WHERE c.session_id=? ORDER BY u.rowid",
            (session_id,),
        ):
            by_id[cid].memory_ids.setdefault((agent, stage), []).append(mid)
        for c in cycles:
            for r in c.responses:
                r.memory_ids = list(c.memory_ids.get((r.agent, r.stage), []))
        return cycles

    # --- sintesis (tahap C): satu per siklus; penyimpanan ulang diabaikan agar muat-ulang tidak menggandakan
    @_locked
    def add_synthesis(self, cycle_id: int, content: str, status: str = R_COMPLETE) -> bool:
        cur = self.db.execute(
            "INSERT OR IGNORE INTO syntheses(cycle_id, content, status, created_at) VALUES (?,?,?,?)",
            (cycle_id, content, status, _now()),
        )
        self.db.commit()
        return cur.rowcount == 1

    # --- ingatan
    @_locked
    def add_memory(self, kind: str, owner: str, scope: str, session_id: int | None, content: str, source_kind: str,
                   source_ref: str | None = None, auto: bool = False) -> int:
        now = _now()
        cur = self.db.execute(
            "INSERT INTO memories(kind, owner, scope, session_id, content, source_kind, source_ref, auto, status, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (kind, owner, scope, session_id, content, source_kind, source_ref, int(auto), M_ACTIVE, now, now),
        )
        self.db.commit()
        return cur.lastrowid

    @_locked
    def get_memory(self, memory_id: int) -> Memory | None:
        r = self.db.execute(f"SELECT {MEMORY_COLS} FROM memories WHERE id=?", (memory_id,)).fetchone()
        return _memory(r) if r else None

    @_locked
    def list_memories(self, owner: str | None = None, status: str | None = None) -> list[Memory]:
        q, args = f"SELECT {MEMORY_COLS} FROM memories WHERE 1=1", []
        if owner:
            q += " AND owner=?"
            args.append(owner)
        if status:
            q += " AND status=?"
            args.append(status)
        return [_memory(r) for r in self.db.execute(q + " ORDER BY id DESC", args)]

    @_locked
    def memory_candidates(self, agent: str | None, session_id: int | None) -> list[Memory]:
        """Pemilihan tahap pertama: HANYA ingatan aktif milik 'shared' atau milik `agent` sendiri, dan hanya lingkup
        lintas sesi atau sesi ini. Ingatan pribadi agen lain tidak pernah ikut."""
        owners = (SHARED,) if agent is None else (SHARED, agent)
        ph = ",".join("?" * len(owners))
        rows = self.db.execute(
            f"SELECT {MEMORY_COLS} FROM memories WHERE status=? AND owner IN ({ph}) AND (scope='global' OR (scope='session' AND session_id=?))"
            " ORDER BY id DESC",
            (M_ACTIVE, *owners, session_id),
        )
        return [_memory(r) for r in rows]

    @_locked
    def update_memory(self, memory_id: int, *, content: str | None = None, scope: str | None = None,
                      session_id: int | None = None, owner: str | None = None, status: str | None = None) -> bool:
        m = self.get_memory(memory_id)
        if m is None:
            return False
        sets, args = ["updated_at=?"], [_now()]
        if content is not None and content != m.content:
            sets += ["content=?", "auto=0"]  # diedit pengguna: bukan lagi kutipan otomatis
            args.append(content)
        for col, val in (("scope", scope), ("session_id", session_id), ("owner", owner), ("status", status)):
            if val is not None:
                sets.append(f"{col}=?")
                args.append(val)
        self.db.execute(f"UPDATE memories SET {', '.join(sets)} WHERE id=?", (*args, memory_id))
        self.db.commit()
        return True

    @_locked
    def delete_memory(self, memory_id: int) -> bool:
        """Menghapus ingatan saja. Transkrip (pesan, respons, jawaban akhir) tidak disentuh; catatan 'dipakai'
        pada respons lama tetap ada dan ditampilkan sebagai ingatan yang sudah dihapus."""
        cur = self.db.execute("DELETE FROM memories WHERE id=?", (memory_id,))
        self.db.commit()
        return cur.rowcount == 1

    @_locked
    def memory_by_source(self, source_ref: str) -> Memory | None:
        r = self.db.execute(f"SELECT {MEMORY_COLS} FROM memories WHERE source_ref=? AND auto=1 LIMIT 1", (source_ref,)).fetchone()
        return _memory(r) if r else None

    @_locked
    def supersede_auto_notes(self, owner: str, session_id: int, except_id: int) -> None:
        """Posisi baru agen menggantikan posisi otomatis lama di sesi yang sama (yang lama ditandai superseded)."""
        self.db.execute(
            "UPDATE memories SET status=?, updated_at=? WHERE auto=1 AND kind='note' AND scope='session' AND owner=? AND session_id=? AND id<>? AND status=?",
            (M_SUPERSEDED, _now(), owner, session_id, except_id, M_ACTIVE),
        )
        self.db.commit()

    @_locked
    def add_memory_use(self, cycle_id: int, agent: str, stage: str, memory_ids: list[int]) -> None:
        self.db.executemany("INSERT INTO memory_use(cycle_id, agent, stage, memory_id) VALUES (?,?,?,?)",
                            [(cycle_id, agent, stage, i) for i in memory_ids])
        self.db.commit()
