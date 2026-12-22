"""The turn controller: listens, decides when a turn ends, drafts, speaks, and gets interrupted."""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic

import numpy as np

from app.pipeline.history import History, heard_text
from app.pipeline.reply import Reply
from app.pipeline.transcript import TranscriptBuffer
from app.telemetry.turn_log import TurnLog, TurnTimer
from app.turn.detector import Event, TurnDetector
from app.types import ProviderError

log = logging.getLogger(__name__)

FRAME_BYTES = 1024  # 512 samples, 16 kHz s16
FRAME_S = 0.032
LEAD_S = 0.3  # words just before detected speech still belong to the turn
FINALIZE_TIMEOUT_S = 1.0
FALSE_END_WINDOW_S = 1.0
DRAFT_BACKOFF_S = 60.0
RECORD_HOLD_S = 1.2  # a turn's record waits until it can no longer prove a false end
MAX_HOLD_S = 10.0  # longer rate limits drop the turn instead of going quiet
FINALIZE = object()


@dataclass
class Turn:
    id: int
    start: float  # audio clock, seconds
    speech_end: float = 0.0  # monotonic
    end: float = 0.0  # audio clock
    draft_task: asyncio.Task | None = None
    draft: Reply | None = None
    reply: Reply | None = None
    draft_used: bool = False
    user_added: bool = False
    response_ms: int | None = None
    interrupted: bool = False
    false_end: bool = False
    finished: bool = False
    logged: bool = False


class Session:
    def __init__(self, settings, vad, stt, llm, tts, playback, send: Callable[[dict], None], log_: TurnLog):
        self.settings = settings
        self.history = History()
        self._vad, self._stt, self._llm, self._tts = vad, stt, llm, tts
        self._playback, self._send, self._log = playback, send, log_
        self._detector = TurnDetector(settings.draft_silence_ms, settings.end_silence_ms, settings.barge_in_ms)
        self._buffer = TranscriptBuffer()
        self._finalized = asyncio.Event()
        self._outbox: asyncio.Queue = asyncio.Queue()  # audio and finalize requests, in order
        self._pending = b""
        self._frames = 0
        self._speech_frames = 0
        self._last_speech = 0.0
        self._state = "listening"
        self._open: Turn | None = None  # utterance being heard
        self._answering: Turn | None = None  # utterance being answered
        self._answer: asyncio.Task | None = None
        self._ended: Turn | None = None  # most recently confirmed turn
        self._turns = 0
        self._replied = 0
        self._false_ends = 0
        self._stt_down = False
        self._no_draft_until = 0.0
        self._llm_blocked_until = 0.0
        self._background: set[asyncio.Task] = set()
        playback.on_first_audio = self._first_audio

    # ---- input ----

    async def feed_audio(self, pcm16k: bytes) -> None:
        """Never waits on a provider: audio is queued and events only start tasks."""
        self._outbox.put_nowait(pcm16k)
        self._pending += pcm16k
        while len(self._pending) >= FRAME_BYTES:
            frame, self._pending = self._pending[:FRAME_BYTES], self._pending[FRAME_BYTES:]
            self._frame(np.frombuffer(frame, np.int16))

    def _frame(self, frame: np.ndarray) -> None:
        events = self._detector.feed(self._vad.probability(frame))
        self._frames += 1
        if self._detector.speaking:
            self._speech_frames += 1
            self._last_speech = monotonic()
        else:
            self._speech_frames = 0
        for event in events:
            self._handle(event)
        turn = self._ended
        if turn and turn.finished and turn.response_ms is not None:
            if self._frames * FRAME_S - turn.end > RECORD_HOLD_S:
                self._write(turn)

    async def client_message(self, message) -> None:
        if not isinstance(message, dict) or message.get("type") != "client_timing":
            return
        turn_id, response_ms = message.get("turn_id"), message.get("response_ms")
        turn = self._ended
        if turn and turn.id == turn_id and isinstance(response_ms, int):
            turn.response_ms = response_ms

    async def run(self) -> None:
        sender = asyncio.create_task(self._send_to_stt())
        try:
            async for result in self._stt.events():
                self._buffer.add(result)
                if result.from_finalize:
                    self._finalized.set()
                if self._open:
                    text = self._buffer.text_since(self._open.start)
                    if text:
                        self._transcript("user", self._open.id, text, final=False)
        finally:
            sender.cancel()

    async def _send_to_stt(self) -> None:
        while True:
            item = await self._outbox.get()
            try:
                if item is FINALIZE:
                    await self._stt.finalize()
                else:
                    await self._stt.send_audio(item)
                    self._stt_down = False
            except ProviderError as error:
                if not self._stt_down:  # once per outage, not once per frame
                    self._stt_down = True
                    self._error(error)

    # ---- turn events ----

    def _handle(self, event: Event) -> None:
        now = self._frames * FRAME_S
        onset = now - self._speech_frames * FRAME_S
        if event is Event.SPEECH_START:
            if self._state == "listening" and not self._open:
                self._open_turn(onset)
        elif event is Event.SUSTAINED:
            if self._state == "speaking":
                self._interrupt()
                self._open_turn(onset)
            elif self._state == "thinking":
                self._take_back(onset)
            elif not self._open:
                self._open_turn(onset)
        elif self._open is None:
            return
        elif event is Event.DRAFT_SILENCE:
            self._open.speech_end = self._last_speech
            if self.settings.draft_enabled and monotonic() >= self._no_draft_until:
                self._open.draft_task = asyncio.create_task(self._draft(self._open))
        elif event is Event.SPEECH_RESUMED:
            self._discard_draft(self._open)
        elif event is Event.END_OF_TURN:
            turn, self._open = self._open, None
            turn.speech_end, turn.end = self._last_speech, now
            self._ended = self._answering = turn
            self._set_state("thinking")
            self._answer = asyncio.create_task(self._respond(turn, monotonic()))

    def _open_turn(self, onset: float, start: float | None = None) -> None:
        previous = self._ended
        false_end = previous is not None and onset - previous.end <= FALSE_END_WINDOW_S
        if false_end:
            self._false_ends += 1
            previous.false_end = True
        if previous:
            self._write(previous)
        self._turns += 1
        self._open = Turn(self._turns, onset - LEAD_S if start is None else start)

    def _take_back(self, onset: float) -> None:
        """Speech resumed before any reply was audible: answer the whole utterance once."""
        turn = self._answering
        self._stop_answer()
        if turn.user_added:
            self.history.pop_user()
        turn.finished = True
        for role in ("user", "assistant"):  # empty text: remove the line from the screen
            self._transcript(role, turn.id, "", final=True)
        self._set_state("listening")
        self._open_turn(onset, start=turn.start)

    def _interrupt(self) -> None:
        turn = self._answering
        reply = turn.reply
        heard = heard_text(reply.words, self._playback.samples_played, self.settings.playback_buffer_ms)
        self._stop_answer()
        self.history.add_assistant(heard)
        turn.interrupted = turn.finished = True
        self._transcript("assistant", turn.id, heard, final=True, interrupted=True)
        self._set_state("listening")
        self._timings(turn)

    def _stop_answer(self) -> None:
        turn = self._answering
        self._playback.flush()
        if self._answer:
            self._answer.cancel()
            self._answer = None
        self._discard_draft(turn)
        if turn.reply:
            turn.reply.mute()
            self._spawn(turn.reply.cancel())
        self._answering = None

    # ---- replies ----

    async def _final_text(self, turn: Turn) -> str:
        self._finalized.clear()
        self._outbox.put_nowait(FINALIZE)
        try:
            await asyncio.wait_for(self._finalized.wait(), FINALIZE_TIMEOUT_S)
        except TimeoutError:
            log.warning("no final transcript within %.1fs; using what arrived", FINALIZE_TIMEOUT_S)
        return self._buffer.text_since(turn.start)

    def _new_reply(self, turn: Turn, text: str) -> Reply:
        reply = Reply(self._llm, self._tts, self.history.messages(text), TurnTimer(turn.id, turn.speech_end))
        reply.on_text = lambda words: self._reply_text(turn, reply, words)
        reply.start()
        reply.task.add_done_callback(self._note_rate_limit)
        return reply

    async def _draft(self, turn: Turn) -> str:
        text = await self._final_text(turn)
        if text and monotonic() >= self._llm_blocked_until:
            turn.draft = self._new_reply(turn, text)
        return text

    def _discard_draft(self, turn: Turn) -> None:
        if turn.draft_task:
            turn.draft_task.cancel()
            turn.draft_task = None
        if turn.draft and turn.draft is not turn.reply:
            self._spawn(turn.draft.cancel())
        turn.draft = None

    async def _respond(self, turn: Turn, confirmed_at: float) -> None:
        try:
            text = await turn.draft_task if turn.draft_task else await self._final_text(turn)
            transcript_at = monotonic()
            if not text:
                self._discard_draft(turn)
                self._buffer.clear_before(turn.end)
                self._done(turn)
                return
            self.history.add_user(text)
            turn.user_added = True
            self._transcript("user", turn.id, text, final=True)
            if turn.draft and turn.draft.user_text == text:
                turn.reply, turn.draft_used = turn.draft, True
            else:
                self._discard_draft(turn)
                hold = self._llm_blocked_until - monotonic()
                if hold > MAX_HOLD_S:
                    raise ProviderError("llm", f"rate limited, retry in {round(hold)} s")
                if hold > 0:
                    await asyncio.sleep(hold)
                self.history.pop_user()
                turn.reply = self._new_reply(turn, text)
                self.history.add_user(text)
            turn.reply.timer.speech_end = turn.speech_end
            turn.reply.timer.mark("turn_confirmed", confirmed_at)
            turn.reply.timer.mark("transcript_final", transcript_at)
            turn.reply.release(self._playback)
            await turn.reply.wait()
            await self._playback.drained()
        except ProviderError as error:
            await self._fail(turn, error)
            return
        except Exception:
            log.exception("reply failed")
            await self._fail(turn, ProviderError("llm", "reply failed; see the server log"))
            return
        self.history.add_assistant(turn.reply.full_text.strip())
        self._replied += 1
        self._transcript("assistant", turn.id, turn.reply.full_text.strip(), final=True)
        self._done(turn)
        self._timings(turn)

    async def _fail(self, turn: Turn, error: ProviderError) -> None:
        """Drop this turn, say why, keep the session."""
        self._playback.flush()
        if turn.reply:
            await turn.reply.cancel()
        if turn.user_added:
            self.history.pop_user()
        self._error(error)
        self._done(turn)

    def _done(self, turn: Turn) -> None:
        turn.finished = True
        self._answering = None
        self._set_state("listening")

    def _first_audio(self) -> None:
        turn = self._answering
        if not turn or not turn.reply:
            return
        turn.reply.timer.mark("audio_first_sent")
        self._buffer.clear_before(turn.end)  # this utterance is answered; never merge it again
        self._set_state("speaking")
        self._timings(turn)

    def _note_rate_limit(self, task: asyncio.Task) -> None:
        error = None if task.cancelled() else task.exception()
        if isinstance(error, ProviderError) and error.retry_after is not None:
            self._no_draft_until = monotonic() + DRAFT_BACKOFF_S
            self._llm_blocked_until = monotonic() + error.retry_after

    # ---- output ----

    def _set_state(self, value: str) -> None:
        if value != self._state:
            self._state = value
            self._send({"type": "state", "value": value})

    def _transcript(self, role, turn_id, text, *, final, interrupted=False) -> None:
        self._send({
            "type": "transcript", "role": role, "turn_id": turn_id,
            "text": text, "final": final, "interrupted": interrupted,
        })

    def _reply_text(self, turn: Turn, reply: Reply, text: str) -> None:
        if turn.reply is reply and self._answering is turn:
            self._transcript("assistant", turn.id, text.strip(), final=False)

    def _timings(self, turn: Turn) -> None:
        if turn.reply:
            self._send({
                "type": "timings", "turn_id": turn.id, "stages": turn.reply.timer.stages(),
                "false_turn_ends": self._false_ends, "turns": self._replied,
            })

    def _error(self, error: ProviderError) -> None:
        log.warning("%s: %s", error.stage, error.message)
        self._send({"type": "error", "stage": error.stage, "message": error.message})

    def _write(self, turn: Turn) -> None:
        if turn.logged or not turn.reply:
            return
        turn.logged = True
        self._spawn(self._log.write({
            "turn_id": turn.id, "stages": turn.reply.timer.stages(), "response_ms": turn.response_ms,
            "interrupted": turn.interrupted, "false_end": turn.false_end, "draft_used": turn.draft_used,
        }))

    def _spawn(self, coroutine) -> None:
        task = asyncio.create_task(coroutine)
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def close(self) -> None:
        if self._open:
            self._discard_draft(self._open)
            self._open = None
        if self._answering:
            self._stop_answer()
        if self._ended:
            self._write(self._ended)
        await asyncio.gather(*self._background, return_exceptions=True)
        await self._stt.close()
        await self._tts.close()
