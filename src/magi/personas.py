"""Memuat profil persona dari file TOML."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

COLORS = {"red", "green", "yellow", "blue", "magenta", "cyan", "white"}
LIST_FIELDS = ("core_values", "priorities")
STR_FIELDS = ("speech_style", "weakness", "change_mind_when")


class PersonaError(Exception):
    pass


@dataclass(frozen=True)
class Persona:
    name: str
    color: str
    core_values: tuple[str, ...]
    priorities: tuple[str, ...]
    speech_style: str
    weakness: str
    change_mind_when: str
    # Opsional (profil lama tanpa field ini tetap valid). Field lain yang tidak dikenal, mis.
    # example_a/example_b dari versi sebelumnya, diabaikan.
    focus: tuple[str, ...] = ()  # lensa khas: apa yang ditimbang paling dulu


def default_path() -> Path | None:
    """Urutan cari: $MAGI_PERSONAS, ./personas.toml, lalu bawaan paket. None = bawaan paket."""
    env = os.environ.get("MAGI_PERSONAS")
    if env:
        return Path(env)
    local = Path("personas.toml")
    return local if local.is_file() else None


def describe_source(path: Path | str | None = None) -> str:
    """Sumber profil yang AKAN dimuat (untuk diagnosis)."""
    if path is None:
        path = default_path()
    if path is None:
        return f"bawaan paket ({resources.files('magi').joinpath('personas.toml')})"
    return str(Path(path).resolve())


def load_personas(path: Path | str | None = None) -> list[Persona]:
    if path is None:
        path = default_path()
    try:
        if path is None:
            raw = resources.files("magi").joinpath("personas.toml").read_bytes()
        else:
            raw = Path(path).read_bytes()
        data = tomllib.loads(raw.decode("utf-8"))
    except OSError as e:
        raise PersonaError(f"Tidak bisa membaca file persona: {e}") from e
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise PersonaError(f"File persona bukan TOML yang valid: {e}") from e
    return parse_personas(data)


def parse_personas(data: dict) -> list[Persona]:
    items = data.get("persona")
    if not isinstance(items, list) or len(items) < 2:
        raise PersonaError("File persona harus berisi minimal dua tabel [[persona]].")
    result: list[Persona] = []
    seen: set[str] = set()
    for i, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise PersonaError(f"Persona #{i} tidak valid.")
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            raise PersonaError(f"Persona #{i}: 'name' wajib berupa teks.")
        name = name.strip()
        if name.upper() in seen:
            raise PersonaError(f"Nama persona ganda: {name}")
        seen.add(name.upper())
        color = item.get("color", "white")
        if color not in COLORS:
            raise PersonaError(f"{name}: color harus salah satu dari {sorted(COLORS)}.")
        fields: dict = {}
        for f in LIST_FIELDS:
            v = item.get(f)
            if not isinstance(v, list) or not v or not all(isinstance(x, str) and x.strip() for x in v):
                raise PersonaError(f"{name}: '{f}' wajib berupa daftar teks tidak kosong.")
            fields[f] = tuple(v)
        for f in STR_FIELDS:
            v = item.get(f)
            if not isinstance(v, str) or not v.strip():
                raise PersonaError(f"{name}: '{f}' wajib berupa teks tidak kosong.")
            fields[f] = v.strip()
        focus = item.get("focus", [])
        if not isinstance(focus, list) or not all(isinstance(x, str) and x.strip() for x in focus):
            raise PersonaError(f"{name}: 'focus' harus berupa daftar teks.")
        fields["focus"] = tuple(focus)
        result.append(Persona(name=name, color=color, **fields))
    return result
