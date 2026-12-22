"""Konfigurasi GUI yang tersimpan (JSON). Terpisah dari profil persona dan dari database.

Lokasi: $MAGI_CONFIG, atau  Linux/macOS: $XDG_CONFIG_HOME/magi/config.json (default ~/.config/magi/config.json),
Windows: %APPDATA%\\magi\\config.json. Tidak berisi percakapan atau rahasia.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from .ollama import DEFAULT_ENDPOINT

DEFAULTS: dict = {
    "model": None,
    "endpoint": DEFAULT_ENDPOINT,
    "num_ctx": 4096,
    "num_predict": 220,
    "no_think": False,
    "read_timeout": 180.0,
    "port": 8765,
    "db": None,  # lokasi database; None = bawaan. Diisi lewat berkas konfigurasi, bukan lewat halaman GUI.
}
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class ConfigError(ValueError):
    """Pesan aman ditampilkan ke pengguna."""


def config_path() -> Path:
    env = os.environ.get("MAGI_CONFIG")
    if env:
        return Path(env)
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "magi" / "config.json"


def validate_value(key: str, value):
    """Mengembalikan nilai yang sudah dibersihkan, atau melempar ConfigError."""
    if key == "model":
        if value is None or (isinstance(value, str) and 0 < len(value) <= 200):
            return value
        raise ConfigError("Nama model tidak valid.")
    if key == "endpoint":
        if not isinstance(value, str):
            raise ConfigError("Endpoint harus berupa teks.")
        u = urlparse(value if "://" in value else "http://" + value)
        if u.scheme != "http" or not u.hostname:
            raise ConfigError("Endpoint harus berbentuk http://host:port.")
        if u.hostname not in LOOPBACK:
            raise ConfigError(
                "GUI hanya menghubungi Ollama di komputer ini (127.0.0.1/localhost). "
                "Untuk server lain, sadar dan sengaja, pakai `magi chat --endpoint`."
            )
        return value.rstrip("/")
    if key == "num_ctx":
        if isinstance(value, bool) or not isinstance(value, int) or not 1024 <= value <= 131072:
            raise ConfigError("Konteks (num_ctx) harus bilangan bulat 1024-131072.")
        return value
    if key == "num_predict":
        if isinstance(value, bool) or not isinstance(value, int) or not 16 <= value <= 4096:
            raise ConfigError("Batas output (num_predict) harus bilangan bulat 16-4096.")
        return value
    if key == "no_think":
        if not isinstance(value, bool):
            raise ConfigError("no_think harus benar/salah.")
        return value
    if key == "read_timeout":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 5 <= value <= 3600:
            raise ConfigError("Timeout baca harus 5-3600 detik.")
        return float(value)
    if key == "db":
        if value is None or (isinstance(value, str) and 0 < len(value) <= 4096 and "\0" not in value):
            return value
        raise ConfigError("Lokasi database tidak valid.")
    if key == "port":
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 65535:
            raise ConfigError("Port harus 0-65535.")
        return value
    raise ConfigError(f"Pengaturan tidak dikenal: {key}")


def validate_patch(patch: dict, current: dict | None = None) -> dict:
    """Memvalidasi sebagian pengaturan. num_predict harus <= setengah num_ctx (sama seperti CLI)."""
    if not isinstance(patch, dict):
        raise ConfigError("Format pengaturan tidak valid.")
    clean = {k: validate_value(k, v) for k, v in patch.items()}
    merged = {**(current or DEFAULTS), **clean}
    if merged["num_predict"] > merged["num_ctx"] // 2:
        raise ConfigError("num_predict harus <= setengah dari num_ctx.")
    return clean


def load(path: Path | None = None) -> tuple[dict, list[str]]:
    """Memuat berkas konfigurasi. Nilai rusak diabaikan (dilaporkan), tidak menggagalkan aplikasi."""
    path = path or config_path()
    notes: list[str] = []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("bukan objek JSON")
    except FileNotFoundError:
        return {}, notes
    except (OSError, ValueError) as e:
        return {}, [f"Konfigurasi {path} tidak bisa dibaca ({e}); memakai bawaan."]
    out: dict = {}
    for k, v in raw.items():
        try:
            out[k] = validate_value(k, v)
        except ConfigError as e:
            notes.append(f"Pengaturan '{k}' diabaikan: {e}")
    return out, notes


def save(cfg: dict, path: Path | None = None) -> Path:
    """Menulis atomik (berkas sementara lalu ganti)."""
    path = path or config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".config-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return path
