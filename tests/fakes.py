"""Ollama palsu untuk pengujian: tanpa GPU, tanpa model asli."""

from __future__ import annotations

import copy

from magi.discussion import Observer
from magi.ollama import OllamaError


class FakeClient:
    def __init__(self, reply=None, fail_at: int | None = None, interrupt_at: int | None = None, partial_then_error_at: int | None = None, reasons: dict | None = None):
        self.calls: list[dict] = []  # tiap panggilan: {"system","user","model"}
        self.reply = reply or (lambda system, user, n: f"jawaban {n} kata kata kata")
        self.fail_at, self.interrupt_at, self.partial_at = fail_at, interrupt_at, partial_then_error_at
        self.reasons = reasons or {}  # nomor panggilan -> done_reason (default 'stop')
        self.received, self.snapshots = [], []
        self.active = 0
        self.max_active = 0
        self.closed = 0

    def chat_stream(self, model, messages, *, num_ctx=4096, num_predict=220, think=None):
        n = len(self.calls)
        self.received.append(messages)  # referensi asli
        self.snapshots.append(copy.deepcopy(messages))  # isi saat dipanggil
        self.calls.append({"model": model, "system": messages[0]["content"], "user": messages[1]["content"], "n": n, "num_predict": num_predict})
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        try:
            if n == self.fail_at:
                raise OllamaError("gagal buatan")
            text = self.reply(messages[0]["content"], messages[1]["content"], n)
            words = text.split(" ")
            for i, w in enumerate(words):
                if n == self.interrupt_at and i == 1:
                    raise KeyboardInterrupt
                if n == self.partial_at and i == 1:
                    raise OllamaError("stream terputus buatan")
                if text:
                    yield w + (" " if i < len(words) - 1 else "")
            return self.reasons.get(n, "stop")
        finally:
            self.active -= 1
            self.closed += 1


class Recorder(Observer):
    def __init__(self):
        self.events = []

    def stage(self, stage):
        self.events.append(("stage", stage))

    def agent_start(self, persona, stage):
        self.events.append(("start", persona.name, stage))

    def agent_done(self, persona, stage, text):
        self.events.append(("done", persona.name, stage))

    def agent_truncated(self, persona, stage, text):
        self.events.append(("truncated", persona.name, stage))

    def agent_abort(self, persona, stage):
        self.events.append(("abort", persona.name, stage))


class GatedClient(FakeClient):
    """FakeClient yang bisa menahan stream setelah token pertama; mendukung list_models dan abort_active."""

    def __init__(self, hold: bool = False, models=None, **kw):
        import threading

        super().__init__(**kw)
        self.hold, self.models = hold, models if models is not None else ["model-uji"]
        self.gate, self.aborted, self.first_token = threading.Event(), threading.Event(), threading.Event()
        self.list_error = None

    def list_models(self):
        if self.list_error:
            raise OllamaError(self.list_error)
        return list(self.models)

    def abort_active(self):
        self.aborted.set()
        self.gate.set()
        return 1

    def chat_stream(self, *a, **k):
        g = super().chat_stream(*a, **k)
        first = True
        while True:
            try:
                tok = next(g)
            except StopIteration as e:
                return e.value
            yield tok
            self.first_token.set()
            if self.hold and first:
                first = False
                self.gate.wait(10)
                if self.aborted.is_set():
                    raise OllamaError("Koneksi diputus (abort).")
