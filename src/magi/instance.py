"""Satu instans GUI per database: catatan instans dan verifikasi identitas sebelum dipakai ulang.

Berkas catatan (JSON, izin 0600) berisi port, token akses, pid, dan database instans yang berjalan. Berkas ini
hanya petunjuk: sebelum dipakai ulang, instans diperiksa lewat /api/identity (butuh token yang cocok) dan harus
mengaku sebagai MAGI dengan pid dan database yang sama. Port yang dipakai program lain atau berkas basi diabaikan.
Lokasi: $MAGI_STATE_DIR, atau $XDG_STATE_HOME/magi (default ~/.local/state/magi), Windows %LOCALAPPDATA%\\magi.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

APP_ID = "magi"


def state_dir() -> Path:
    env = os.environ.get("MAGI_STATE_DIR")
    if env:
        return Path(env)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "magi"
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "magi"


def norm_db(db_path) -> str:
    return str(Path(db_path).expanduser().resolve())


def record_path(db_path) -> Path:
    return state_dir() / f"instance-{hashlib.sha256(norm_db(db_path).encode()).hexdigest()[:10]}.json"


def write(db_path, port: int, token: str, version: str) -> Path:
    path = record_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"app": APP_ID, "pid": os.getpid(), "port": port, "token": token, "db": norm_db(db_path), "version": version}
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".instance-", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return path


def remove(db_path) -> None:
    """Menghapus catatan hanya bila milik proses ini."""
    path = record_path(db_path)
    try:
        if json.loads(path.read_text(encoding="utf-8")).get("pid") == os.getpid():
            path.unlink()
    except (OSError, ValueError):
        pass


def find_running(db_path, timeout: float = 1.5) -> dict | None:
    """Instans MAGI yang terverifikasi untuk database ini: {"pid","port","url"}; selain itu None."""
    path = record_path(db_path)
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
        port, token, pid = int(rec["port"]), str(rec["token"]), int(rec["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if rec.get("db") != norm_db(db_path) or not 0 < port < 65536:
        return None
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/identity", headers={"Cookie": f"magi_access={token}", "Host": f"127.0.0.1:{port}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ident = json.load(r)
    except (OSError, ValueError, urllib.error.URLError):
        return None
    if not isinstance(ident, dict) or ident.get("app") != APP_ID or ident.get("pid") != pid or ident.get("db") != norm_db(db_path):
        return None
    return {"pid": pid, "port": port, "url": f"http://127.0.0.1:{port}/?t={token}"}
