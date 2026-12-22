"""Klien Ollama minimal (stdlib saja). Semua panggilan sinkron dan berurutan."""

from __future__ import annotations

import http.client
import json
import socket
import threading
from collections.abc import Generator
from urllib.parse import urlparse

DEFAULT_ENDPOINT = "http://127.0.0.1:11434"


class OllamaError(Exception):
    """Kegagalan inference/API. Pesannya aman ditampilkan ke pengguna."""


class OllamaUnavailable(OllamaError):
    """Ollama tidak bisa dihubungi."""


class NDJSONParser:
    """Memecah aliran byte menjadi objek JSON per baris.

    Potongan jaringan boleh berakhir di tengah baris, bahkan di tengah
    karakter UTF-8; decoding hanya dilakukan pada baris yang sudah lengkap.
    """

    def __init__(self) -> None:
        self._buf = b""

    def feed(self, chunk: bytes) -> list[dict]:
        self._buf += chunk
        *lines, self._buf = self._buf.split(b"\n")
        return [o for line in lines if (o := self._parse(line)) is not None]

    def finish(self) -> list[dict]:
        rest, self._buf = self._buf, b""
        o = self._parse(rest)
        return [] if o is None else [o]

    @staticmethod
    def _parse(line: bytes) -> dict | None:
        line = line.strip()
        if not line:
            return None
        try:
            obj = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            raise OllamaError(f"Aliran dari Ollama rusak (bukan JSON valid): {e}") from e
        if not isinstance(obj, dict):
            raise OllamaError("Aliran dari Ollama berisi objek yang tidak dikenal.")
        return obj


def _explain(status: int, message: str, model: str | None = None) -> str:
    low = message.lower()
    if status == 404 or "not found" in low:
        return f"Model '{model}' tidak ditemukan di Ollama. Cek `ollama list` atau jalankan `ollama pull {model}` sendiri."
    if "memory" in low or "oom" in low or "out of memory" in low:
        return (
            f"Ollama kehabisan memori: {message}. "
            "Turunkan konteks (--ctx 3072; di bawah itu prompt persona tidak muat) atau pilih model yang lebih kecil lewat /model."
        )
    return f"Ollama mengembalikan error ({status}): {message}"


class OllamaClient:
    def __init__(self, endpoint: str = DEFAULT_ENDPOINT, connect_timeout: float = 5.0, read_timeout: float = 180.0):
        u = urlparse(endpoint if "://" in endpoint else "http://" + endpoint)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise ValueError(f"Endpoint tidak valid: {endpoint}")
        self.endpoint = endpoint.rstrip("/")
        self._u = u
        self.connect_timeout = connect_timeout
        # read_timeout besar karena pemuatan model pertama bisa lama.
        self.read_timeout = read_timeout
        self._active: set = set()
        self._active_lock = threading.Lock()

    def _connect(self) -> http.client.HTTPConnection:
        cls = http.client.HTTPSConnection if self._u.scheme == "https" else http.client.HTTPConnection
        conn = cls(self._u.hostname, self._u.port, timeout=self.connect_timeout)
        try:
            conn.connect()
        except OSError as e:
            conn.close()
            raise OllamaUnavailable(
                f"Tidak bisa terhubung ke Ollama di {self.endpoint} ({e}). "
                "Pastikan Ollama berjalan (`ollama serve` atau aplikasi Ollama) dan endpoint benar."
            ) from e
        if conn.sock is not None:
            conn.sock.settimeout(self.read_timeout)
        return conn

    def abort_active(self) -> int:
        """Memutus koneksi stream yang sedang berjalan dari thread lain (untuk tombol Berhenti).

        Bacaan yang sedang menunggu langsung berhenti. Server Ollama mungkin masih menyelesaikan
        komputasi sesaat. Mengembalikan jumlah koneksi yang diputus."""
        with self._active_lock:
            socks = list(self._active)
        n = 0
        for sk in socks:
            try:
                if sk is not None:
                    sk.shutdown(socket.SHUT_RDWR)
                    n += 1
            except OSError:
                pass
        return n

    def list_models(self) -> list[str]:
        conn = self._connect()
        try:
            conn.request("GET", "/api/tags")
            resp = conn.getresponse()
            body = resp.read()
            if resp.status != 200:
                raise OllamaError(_explain(resp.status, body.decode("utf-8", "replace")[:200]))
            data = json.loads(body.decode("utf-8"))
            return sorted(m["name"] for m in data.get("models", []) if "name" in m)
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:
            raise OllamaError(f"Gagal membaca daftar model: {e}") from e
        finally:
            conn.close()

    def chat_stream(
        self,
        model: str,
        messages: list[dict],
        *,
        num_ctx: int = 4096,
        num_predict: int = 220,
        think: bool | None = None,
    ) -> Generator[str, None, str]:
        """Hasilkan potongan teks; NILAI RETURN generator adalah done_reason ("stop" atau "length").

        - "stop"   : model selesai sendiri (respons lengkap).
        - "length" : berhenti karena batas num_predict/konteks (respons TERPOTONG).
        Stream yang putus sebelum penanda done, error API, atau done_reason tak dikenal
        melempar OllamaError. Tidak ada percobaan ulang dan batas token tidak diubah.

        Menutup generator (atau Ctrl+C) menutup koneksi; server Ollama mungkin
        masih menyelesaikan komputasi yang sedang berjalan sesaat.
        """
        payload: dict = {
            "model": model,
            "messages": messages,
            "stream": True,
            "options": {"num_ctx": num_ctx, "num_predict": num_predict},
        }
        if think is not None:  # hanya dikirim bila diminta; tidak semua model mendukung
            payload["think"] = think
        conn = self._connect()
        sock = conn.sock  # http.client melepas conn.sock setelah getresponse() pada koneksi 'close'; simpan sendiri
        with self._active_lock:
            self._active.add(sock)
        try:
            reason: str | None = None
            try:
                conn.request("POST", "/api/chat", body=json.dumps(payload), headers={"Content-Type": "application/json"})
                resp = conn.getresponse()
                if resp.status != 200:
                    raw = resp.read().decode("utf-8", "replace")
                    try:
                        msg = json.loads(raw).get("error", raw)
                    except ValueError:
                        msg = raw
                    raise OllamaError(_explain(resp.status, str(msg)[:300], model))
                parser = NDJSONParser()
                while True:
                    chunk = resp.read1(4096)
                    if not chunk:
                        break
                    for obj in parser.feed(chunk):
                        r = yield from self._handle(obj, model, num_predict)
                        reason = reason or r
                for obj in parser.finish():
                    r = yield from self._handle(obj, model, num_predict)
                    reason = reason or r
            except (OSError, http.client.HTTPException) as e:
                raise OllamaError(f"Koneksi ke Ollama terputus atau timeout saat membaca stream: {e}") from e
            if reason is None:
                raise OllamaError("Stream Ollama berakhir sebelum selesai (tidak ada penanda done); respons tidak lengkap.")
            return reason
        finally:
            with self._active_lock:
                self._active.discard(sock)
            conn.close()

    @staticmethod
    def _handle(obj: dict, model: str, num_predict: int) -> Generator[str, None, str | None]:
        """Meneruskan teks; mengembalikan done_reason jika objek ini penanda akhir, selain itu None."""
        if "error" in obj:
            raise OllamaError(_explain(500, str(obj["error"])[:300], model))
        text = (obj.get("message") or {}).get("content") or ""
        if text:
            yield text
        if not obj.get("done"):
            return None
        reason = obj.get("done_reason")
        if reason is None:
            # Ollama lama tidak mengirim done_reason. Tebakan terbaik: jumlah token yang
            # dihasilkan menyentuh batas berarti terpotong. Hanya heuristik.
            n = obj.get("eval_count")
            reason = "length" if isinstance(n, int) and n >= num_predict else "stop"
        if reason not in ("stop", "length"):
            raise OllamaError(f"Ollama mengakhiri stream dengan done_reason tak dikenal: {reason!r}; respons tidak dianggap lengkap.")
        return reason
