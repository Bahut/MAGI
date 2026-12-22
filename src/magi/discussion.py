"""Pengatur diskusi: tahap A (3), tahap B (3), lalu tahap C (jawaban akhir) = 7 panggilan model berurutan. Tanpa I/O terminal."""

from __future__ import annotations

from dataclasses import dataclass

from . import calc, kinds, memory, prompts
from .ollama import OllamaError
from .personas import Persona
from .store import COMPLETED, FAILED, R_COMPLETE, R_TRUNCATED, STAGE_A, STAGE_B, STAGE_C, STOPPED, Store

# Penanda untuk tahap C pada Observer/payload. BUKAN persona keempat: tanpa profil, tanpa respons tersimpan sebagai
# persona; jawabannya disimpan terpisah (tabel syntheses) dan prompt sistemnya tidak memuat identitas persona.
SYNTH = Persona(name="MAGI", color="white", core_values=(), priorities=(), speech_style="", weakness="", change_mind_when="")
MAX_LISTEN_LOOKBACK = 6  # permintaan 'didengarkan dulu' di pesan sebelumnya masih berlaku selama pesan terbaru tidak meminta saran
SYNTH_PREDICT_FACTOR = 3  # batas keluaran jawaban akhir = 3x satu respons persona (2x terbukti mepet: jawaban ~200 kata terpotong pada 440 token)


class TruncatedResponse(OllamaError):
    """Respons berhenti karena batas output (done_reason=length). Disimpan sebagai 'truncated'."""


class PromptTooLong(Exception):
    """Pesan pengguna tidak muat di anggaran konteks. Tidak ada siklus yang dibuat."""


class SynthesisDoesNotFit(OllamaError):
    """Masukan wajib tahap C (pesan + enam respons) tidak muat. Tahap C tidak dijalankan; enam respons tetap tersimpan."""


@dataclass
class CycleResult:
    cycle_id: int
    seq: int
    status: str
    error: str | None = None


class Observer:
    """Callback tampilan. Kelas dasar tidak melakukan apa pun."""

    def stage(self, stage: str) -> None: ...
    def agent_start(self, persona: Persona, stage: str) -> None: ...
    def token(self, persona: Persona, text: str) -> None: ...
    def agent_done(self, persona: Persona, stage: str, text: str) -> None: ...
    def agent_abort(self, persona: Persona, stage: str) -> None: ...
    def agent_truncated(self, persona: Persona, stage: str, text: str) -> None: ...


def rotate(personas: list[Persona], seq: int) -> list[Persona]:
    k = (seq - 1) % len(personas)
    return personas[k:] + personas[:k]


class Discussion:
    def __init__(
        self,
        store: Store,
        client,
        personas: list[Persona],
        model: str,
        *,
        num_ctx: int = 4096,
        num_predict: int = 220,
        think: bool | None = None,
        observer: Observer | None = None,
        payload_sink=None,
        cancel=None,
        synthesis: bool = True,
        use_memory: bool = True,
        use_calc: bool = False,
        calc_history: bool = False,
        memory_conflict: str = "off",
        memory_note: bool = False,
        listen_prompts: bool = False,
    ):
        self.store, self.client, self.personas = store, client, personas
        self.model, self.num_ctx, self.num_predict, self.think = model, num_ctx, num_predict, think
        self.observer = observer or Observer()
        # Debug opsional (default mati): dipanggil dengan dict payload request sebelum tiap panggilan model.
        self.payload_sink = payload_sink
        # Objek dengan is_set() (mis. threading.Event). Dipakai GUI; terminal memakai KeyboardInterrupt.
        self.cancel = cancel
        self.synthesis, self.use_memory, self.use_calc, self.calc_history, self.memory_conflict = synthesis, use_memory, use_calc, calc_history, memory_conflict
        self.listen_prompts = listen_prompts  # varian prompt 'didengarkan dulu': MATI secara default (menaikkan salah-atribusi perasaan, EVALUATION.md §17)
        self.memory_note = memory_note  # catatan status ingatan di prompt: MATI secara default (tidak terbukti membantu, EVALUATION.md §17)

    # --- anggaran konteks (perkiraan karakter/3, lihat prompts.py)
    def prompt_budget(self) -> int:
        margin = max(128, self.num_ctx // 20)
        return self.num_ctx - self.num_predict - margin

    @property
    def synth_predict(self) -> int:
        return min(self.num_predict * SYNTH_PREDICT_FACTOR, self.num_ctx // 2)

    def synth_budget(self) -> int:
        return self.num_ctx - self.synth_predict - max(128, self.num_ctx // 20)

    def _synth_base(self, user_text: str, a_block: str, b_block: str) -> int:
        """Token wajib tahap C: prompt sistem + pesan terbaru + enam respons (tanpa fakta/konteks opsional)."""
        return (prompts.estimate_tokens(prompts.synth_system_prompt()) + prompts.estimate_tokens(prompts.synth_prompt("", "", user_text, a_block, b_block))
                + 2 * prompts.MSG_OVERHEAD_TOKENS)

    def _check_synth(self, user_text: str) -> None:
        dummy = {p.name: "x" * (self.num_predict * prompts.CHARS_PER_TOKEN) for p in self.personas}
        block = prompts.render_stage(self.personas, dummy, "A")
        need, budget = self._synth_base(user_text, block, block), self.synth_budget()
        if need > budget:
            raise PromptTooLong(
                f"Jawaban akhir (tahap C) butuh ~{need} token wajib (pesan + enam respons) dari anggaran ~{budget} untuk konteks "
                f"{self.num_ctx} (angka perkiraan). Naikkan --ctx atau pendekkan pesan. Pesanmu tidak dipotong dan tidak dikirim."
            )

    def _required(self, user_text: str, opinions: str) -> int:
        """Token wajib terbesar (profil + tahap B dengan tiga pendapat penuh) di antara semua agen."""
        worst = 0
        for p in self.personas:
            sys_t = prompts.estimate_tokens(prompts.system_prompt(p)) + prompts.MSG_OVERHEAD_TOKENS
            b = prompts.estimate_tokens(prompts.stage_b_prompt("", user_text, opinions, p.name)) + prompts.MSG_OVERHEAD_TOKENS
            worst = max(worst, sys_t + b)
        return worst

    def _history_budget(self, user_text: str) -> int:
        """Token tersisa untuk riwayat+ingatan setelah profil, pesan terbaru, dan (tahap B) tiga pendapat dicadangkan.

        Melempar PromptTooLong jika bagian wajib saja sudah melebihi anggaran (termasuk bagian wajib tahap C).
        """
        if self.synthesis:
            self._check_synth(user_text)
        dummy = "x" * (self.num_predict * prompts.CHARS_PER_TOKEN)
        opinions = prompts.render_opinions(self.personas, {p.name: dummy for p in self.personas})
        worst = self._required(user_text, opinions)
        budget = self.prompt_budget()
        if worst > budget:
            base = self._required("", opinions)
            if base > budget:  # profil + aturan saja sudah tidak muat, apa pun isi pesannya
                raise PromptTooLong(
                    f"Konteks {self.num_ctx} token terlalu kecil untuk profil persona, aturan, dan tiga pendapat tahap B "
                    f"(kebutuhan minimum ~{base} dari anggaran ~{budget}; semua angka perkiraan). "
                    "Naikkan --ctx (mis. 3072 atau 4096) atau perpendek profil persona/contoh di personas.toml."
                )
            msg_tokens = prompts.estimate_tokens(user_text)
            raise PromptTooLong(
                f"Pesan terlalu panjang untuk konteks {self.num_ctx} token "
                f"(pesanmu ~{msg_tokens} token; kebutuhan wajib tahap B ~{worst} dari anggaran ~{budget}; semua angka perkiraan). "
                "Pendekkan pesan, atau naikkan konteks dengan --ctx (butuh lebih banyak VRAM/RAM). "
                "Pesanmu tidak dipotong dan tidak dikirim."
            )
        return budget - worst

    def check_fits(self, user_text: str) -> None:
        """Melempar PromptTooLong bila pesan tidak muat di anggaran konteks (tanpa membuat siklus)."""
        self._history_budget(user_text.strip())

    def _cancelled(self) -> bool:
        return self.cancel is not None and self.cancel.is_set()

    def _memory_block(self, cands: list, user_text: str, room: int, exclude: set) -> tuple[str, list[int]]:
        """Blok ingatan untuk satu request: isi terpilih, atau pernyataan keadaan (tidak ada yang berlaku / tidak ada yang dipilih)."""
        eligible = [m for m in cands if not (m.auto and memory.source_cycle(m) in exclude)]  # catatan yang sudah ada di riwayat tidak dihitung
        mems = memory.select(cands, user_text, room, exclude, self.memory_conflict)
        return memory.render(mems, user_text, self.memory_conflict, len(eligible) if self.memory_note else None), [m.id for m in mems]

    def _agent_context(self, p: Persona, past, user_text: str, session_id: int, remaining: int) -> tuple[str, str, list[int]]:
        """Riwayat lalu ingatan untuk satu agen. Keduanya opsional dan dipangkas lebih dulu; pesan terbaru dan aturan tidak."""
        reserve = min(memory.MEM_TOKENS, remaining // 3) if self.use_memory else 0
        hist, ids = prompts.render_history_ids(past, p.name, self.personas, remaining - reserve)
        if not self.use_memory:
            return hist, "", []
        room = min(memory.MEM_TOKENS, remaining - prompts.estimate_tokens(hist) - 40) if hist else min(memory.MEM_TOKENS, remaining - 40)
        if room <= 0:
            return hist, "", []
        text, used = self._memory_block(self.store.memory_candidates(p.name, session_id), user_text, room, ids)
        return hist, text, used

    def _note_position(self, session_id: int, cycle_id: int, agent: str, text: str) -> None:
        """Mencatat posisi dari respons tahap B yang LENGKAP (kutipan apa adanya, bukan ringkasan AI). Satu per sumber."""
        ref = f"cycle:{cycle_id}:B:{agent}"
        if self.store.memory_by_source(ref) is None:
            mid = self.store.add_memory("note", agent, "session", session_id, text, "response", ref, auto=True)
            self.store.supersede_auto_notes(agent, session_id, mid)

    def run_cycle(self, session_id: int, user_text: str) -> CycleResult:
        user_text = user_text.strip()
        remaining = self._history_budget(user_text)
        past = self.store.get_cycles(session_id)
        cycle_id, seq = self.store.start_cycle(session_id, user_text, self.model, synth=self.synthesis)
        order = rotate(self.personas, seq)
        opinions: dict[str, str] = {}
        finals: dict[str, str] = {}
        pos = 0
        kind = kinds.classify(user_text)  # deterministik, tanpa panggilan model; hanya memilih petunjuk tugas
        listen = self.listen_prompts and kinds.listening_mode(user_text, [c.user_message for c in past[-MAX_LISTEN_LOOKBACK:]])  # permintaan "didengarkan dulu"
        note = calc.calc_note(user_text, [c.user_message for c in past[-2:]] if self.calc_history else ()) if self.use_calc else ""  # hasil hitung ekspresi eksplisit (opsional)
        if note:
            cost = prompts.estimate_tokens(note)
            note, remaining = (note, remaining - cost) if remaining - cost >= 100 else ("", remaining)  # opsional: dilepas bila sempit
        try:
            ctx = {p.name: self._agent_context(p, past, user_text, session_id, remaining) for p in self.personas}
            self.observer.stage(STAGE_A)
            for p in order:
                hist, mem, ids = ctx[p.name]
                opinions[p.name] = self._speak(cycle_id, p, STAGE_A, pos, prompts.stage_a_prompt(hist, user_text, mem, kind, note, listen), mem_ids=ids)
                pos += 1
            block = prompts.render_opinions(self.personas, opinions)  # sama persis untuk semua agen
            self.observer.stage(STAGE_B)
            for p in order:
                hist, mem, ids = ctx[p.name]
                finals[p.name] = self._speak(cycle_id, p, STAGE_B, pos, prompts.stage_b_prompt(hist, user_text, block, p.name, mem, kind, note, listen), mem_ids=ids)
                if self.use_memory:
                    self._note_position(session_id, cycle_id, p.name, finals[p.name])
                pos += 1
            if self.synthesis:  # hanya setelah enam respons LENGKAP; kegagalan sebelumnya tidak sampai ke sini
                self.observer.stage(STAGE_C)
                self._synthesize(cycle_id, session_id, user_text, past, opinions, finals, pos, note, listen)
        except KeyboardInterrupt:
            self.store.finish_cycle(cycle_id, STOPPED, "Dihentikan pengguna.")
            return CycleResult(cycle_id, seq, STOPPED, "Dihentikan pengguna.")
        except OllamaError as e:
            if self._cancelled():  # koneksi diputus oleh Berhenti, bukan kegagalan inference
                self.store.finish_cycle(cycle_id, STOPPED, "Dihentikan pengguna.")
                return CycleResult(cycle_id, seq, STOPPED, "Dihentikan pengguna.")
            self.store.finish_cycle(cycle_id, FAILED, str(e))
            return CycleResult(cycle_id, seq, FAILED, str(e))
        except Exception as e:
            self.store.finish_cycle(cycle_id, FAILED, f"{type(e).__name__}: {e}")
            raise
        self.store.finish_cycle(cycle_id, COMPLETED)
        return CycleResult(cycle_id, seq, COMPLETED)

    def _synthesize(self, cycle_id: int, session_id: int, user_text: str, past, opinions: dict, finals: dict, pos: int, note: str = "", listen: bool = False) -> None:
        """Tahap C: permintaan BARU tanpa persona. Masukan: pesan terbaru, fakta bersama yang relevan, pesan pengguna
        sebelumnya, dan enam respons lengkap. Catatan pribadi agen tidak ikut."""
        a_block = prompts.render_stage(self.personas, opinions, "A")
        b_block = prompts.render_stage(self.personas, finals, "B")
        optional = self.synth_budget() - self._synth_base(user_text, a_block, b_block)
        if optional < 0:
            raise SynthesisDoesNotFit(
                "Jawaban akhir tidak disusun: masukan wajib tahap C (pesan + enam respons) tidak muat di konteks "
                f"{self.num_ctx}. Enam respons tetap tersimpan; naikkan --ctx bila ingin jawaban akhir."
            )
        if note and prompts.estimate_tokens(note) <= optional - 80:
            optional -= prompts.estimate_tokens(note)
        else:
            note = ""
        used, mem_text = [], ""
        if self.use_memory and optional > 80:
            mem_text, used = self._memory_block(self.store.memory_candidates(None, session_id), user_text, min(memory.MEM_TOKENS, optional // 2) - 40, set())
        left = optional - (prompts.estimate_tokens(mem_text) if mem_text else 0)
        context = prompts.render_user_context(past, left) if left > 0 else ""
        self._speak(cycle_id, SYNTH, STAGE_C, pos, prompts.synth_prompt(context, mem_text, user_text, a_block, b_block, note, listen),
                    system=prompts.synth_system_prompt(), num_predict=self.synth_predict, mem_ids=used)

    def _on_token(self, parts: list, p: Persona, tok: str) -> None:
        parts.append(tok)
        self.observer.token(p, tok)
        if self._cancelled():
            raise KeyboardInterrupt

    def _speak(self, cycle_id: int, p: Persona, stage: str, position: int, user_prompt: str, *, system: str | None = None,
               num_predict: int | None = None, mem_ids=()) -> str:
        npred = num_predict or self.num_predict
        messages = [
            {"role": "system", "content": system if system is not None else prompts.system_prompt(p)},
            {"role": "user", "content": user_prompt},
        ]
        if self.payload_sink:
            self.payload_sink({
                "cycle_id": cycle_id, "position": position, "stage": stage, "agent": p.name, "model": self.model,
                "options": {"num_ctx": self.num_ctx, "num_predict": npred, "think": self.think},
                "memory_ids": list(mem_ids),
                "messages": messages,
            })
        if self._cancelled():
            raise KeyboardInterrupt
        self.observer.agent_start(p, stage)
        parts: list[str] = []
        stream = self.client.chat_stream(
            self.model, messages, num_ctx=self.num_ctx, num_predict=npred, think=self.think
        )
        try:
            # Nilai return generator = done_reason. Klien tiruan lama yang tidak melaporkannya
            # dianggap "stop".
            reason = _drain(stream, lambda tok: self._on_token(parts, p, tok)) or "stop"
        except BaseException:
            self.observer.agent_abort(p, stage)  # stream putus/dibatalkan: tidak disimpan
            raise
        finally:
            close = getattr(stream, "close", None)
            if close:
                close()  # menutup koneksi HTTP bila stream belum habis
        text = "".join(parts).strip()
        if not text:
            self.observer.agent_abort(p, stage)
            hint = (
                f"Model berhenti karena batas output ({npred} token) tanpa teks; model 'thinking' sering begini. "
                "Coba --no-think, model lain, atau --num-predict lebih besar."
                if reason == "length"
                else "Coba model lain atau --no-think."
            )
            raise OllamaError(f"{p.name} mengembalikan respons kosong (done_reason={reason}). {hint}")
        if reason == "length":
            # Disimpan hanya untuk pemeriksaan; bukan pendapat lengkap, tidak masuk riwayat/tahap B.
            if stage == STAGE_C:
                self.store.add_synthesis(cycle_id, text, R_TRUNCATED)
                self.observer.agent_truncated(p, stage, text)
                if mem_ids:
                    self.store.add_memory_use(cycle_id, p.name, stage, list(mem_ids))
                raise TruncatedResponse(
                    f"Jawaban akhir terpotong oleh batas output ({npred} token, done_reason=length). Disimpan sebagai TRUNCATED "
                    "untuk pemeriksaan dan tidak ditampilkan sebagai jawaban lengkap. Enam respons persona tetap tersimpan lengkap. "
                    "MAGI tidak mengulang otomatis; naikkan --num-predict sendiri bila perlu."
                )
            self.store.add_response(cycle_id, p.name, stage, position, text, R_TRUNCATED)
            self.observer.agent_truncated(p, stage, text)
            raise TruncatedResponse(
                f"Respons {p.name} (tahap {stage}) terpotong oleh batas output --num-predict={self.num_predict} "
                "(done_reason=length). Disimpan sebagai TRUNCATED untuk pemeriksaan, tidak dipakai sebagai pendapat lengkap, "
                "dan siklus dihentikan. MAGI tidak mengulang atau menaikkan batas otomatis; kamu bisa menaikkan "
                "--num-predict sendiri (lalu mulai ulang) atau meminta jawaban lebih ringkas."
            )
        if stage == STAGE_C:
            self.store.add_synthesis(cycle_id, text, R_COMPLETE)  # satu per siklus; penyimpanan ulang diabaikan
        else:
            self.store.add_response(cycle_id, p.name, stage, position, text, R_COMPLETE)
        if mem_ids:
            self.store.add_memory_use(cycle_id, p.name, stage, list(mem_ids))
        self.observer.agent_done(p, stage, text)
        return text


def _drain(stream, on_token):
    """Habiskan generator dan kembalikan nilai return-nya (done_reason)."""
    while True:
        try:
            tok = next(stream)
        except StopIteration as e:
            return e.value
        on_token(tok)
