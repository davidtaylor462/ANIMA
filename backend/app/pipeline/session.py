"""The turn controller: listens, decides when a turn ends, drafts, speaks, and gets interrupted."""

import asyncio
import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from math import ceil
from time import monotonic

import numpy as np

from app.emotion.outputs import cut_in_after, describe, style
from app.emotion.state import SCENES, TICK_S, Mood
from app.emotion.voice import VoiceMeter
from app.memory.recall import Recall
from app.pipeline.backchannel import make_clips
from app.pipeline.history import History, heard_text
from app.pipeline.reply import Reply
from app.pipeline.transcript import TranscriptBuffer
from app.telemetry.turn_log import TurnLog, TurnTimer
from app.turn.detector import Event, TurnDetector
from app.turn.words import classify, commands_stop, only_stop
from app.types import ProviderError

log = logging.getLogger(__name__)

FRAME_BYTES = 1024  # 512 samples, 16 kHz s16
FRAME_S = 0.032
LEAD_S = 0.3  # words just before detected speech still belong to the turn
FINALIZE_TIMEOUT_S = 1.0
FALSE_END_WINDOW_S = 1.3  # from the end of speech, so every setting is judged alike
SCORE_WINDOW_BYTES = 8 * 32000
OVERLAP_HOLD_MARGIN_MS = 500
CUT_IN_INSTRUCTION = (
    "The user has been talking for a while and you are choosing to cut in. In one short, kind sentence, "
    "reflect one thing they said or ask one question about it."
)
DRAFT_BACKOFF_S = 60.0
RATING_BACKOFF_S = 60.0
VOICE_FRESH_S = 1.5
MOMENT_NOTE = (
    f"You can send the user a short animated clip of yourself: {', '.join(SCENES.values())}. "
    "When they ask to see one of these, say you will try to send it; never say it has already arrived."
)
MAX_REJECTED_RATINGS = 3  # in a row, before giving up on them
RECORD_HOLD_S = 1.6  # a turn's record waits until it can no longer prove a false end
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
    wordless: bool = False
    false_end: bool = False
    finished: bool = False
    logged: bool = False
    speech_end_at: float = 0.0  # audio clock
    score: float | None = None
    decision: str = "silence"
    cut_in: bool = False  # Anima took the floor: only stop words stop her
    after_stop: bool = False  # opened by interrupting her
    mood: list[float] | None = None  # the mood the reply was made in
    rating: asyncio.Task | None = None
    audible: bool = False
    clip: object = None  # a Moment waiting until the words can no longer be taken back
    epoch: int = 0  # deletes start a new one: older talk is neither kept nor saved
    noted: bool = False  # handed to memory
    memories: int = 0  # used in the reply
    memory_ms: int = 0
    memory_ids: list[int] | None = None
    follow_up_ids: list[int] | None = None


@dataclass
class Overlap:
    """A sound made while Anima speaks, not yet judged."""

    onset: float  # audio clock
    since: float  # audio clock when she lowered her voice


class Session:
    def __init__(self, settings, vad, stt, llm, tts, playback, send: Callable[[dict], None], log_: TurnLog, scorer=None, rater=None, memory=None):
        self.settings = settings
        self.history = History()
        self._vad, self._stt, self._llm, self._tts = vad, stt, llm, tts
        self._playback, self._send, self._log = playback, send, log_
        self._scorer = scorer
        self._rater = rater
        self._memory = Recall(memory, send) if memory and settings.memory_enabled else None
        self._epoch = 0
        self._mood = Mood()
        self._voice = VoiceMeter()
        self._ratings: set[asyncio.Task] = set()
        self._rating_blocked_until = 0.0
        self._ratings_asked = 0
        self._rating_applied = 0
        self._ratings_rejected = 0
        self._mood_note = ""
        self._unasked_clip_at = float("-inf")
        self._next_tick = TICK_S
        self._sent_mood: dict | None = None
        self._detector = TurnDetector(settings.draft_silence_ms, settings.end_silence_ms, settings.barge_in_ms)
        self._buffer = TranscriptBuffer()
        self._finalized = asyncio.Event()  # set whenever a final result arrives
        self._covered = 0.0  # audio clock up to which words are final
        self._speech_at = 0.0  # audio clock of the last speech frame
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
        self._recent = bytearray()  # the last seconds of audio, for scoring
        self._silent_frames = 0
        self._score_task: asyncio.Task | None = None
        self._overlap: Overlap | None = None
        self._waiting: Turn | None = None  # said during a cut-in, answered after it
        self._clips: list[bytes] = []
        self._clip_task: asyncio.Task | None = None
        self._last_sound = float("-inf")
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
        self._recent += frame.tobytes()
        del self._recent[:-SCORE_WINDOW_BYTES]
        self._silent_frames = 0 if self._detector.speaking else self._silent_frames + 1
        if self._detector.speaking:
            self._speech_frames += 1
            self._last_speech = monotonic()
            self._speech_at = self._frames * FRAME_S
        else:
            self._speech_frames = 0
        for event in events:
            self._handle(event)
        if self._overlap and self._silent_frames == self._draft_frames:
            self._outbox.put_nowait(FINALIZE)  # the sound stopped: ask for its words now
        self._check_floor()
        if self.settings.emotion_enabled:
            self._feel(frame)
        if self._memory and self._open:
            self._memory.tick(self._frames * FRAME_S)
        turn = self._ended
        if turn and turn.finished and turn.response_ms is not None and not self._overlap:
            if self._frames * FRAME_S - turn.end > RECORD_HOLD_S:
                self._write(turn)

    async def client_message(self, message) -> None:
        if not isinstance(message, dict):
            return
        if self._memory and message.get("type") == "memory_delete_all":
            await self._delete_memory(None)
        if self._memory and message.get("type") == "memory_delete" and type(message.get("id")) is int:
            await self._delete_memory(message["id"])
        if message.get("type") == "face":
            self._see(message.get("valence"), message.get("arousal"))
        if message.get("type") != "client_timing":
            return
        turn_id, response_ms = message.get("turn_id"), message.get("response_ms")
        turn = self._ended
        if turn and turn.id == turn_id and isinstance(response_ms, int):
            turn.response_ms = response_ms

    async def run(self) -> None:
        sender = asyncio.create_task(self._send_to_stt())
        if self._memory:
            if self.settings.emotion_enabled:
                self._mood.affinity = self._memory.service.store.affinity(self._mood.affinity)
            self._memory.start()
        if self._scorer and self.settings.backchannel_enabled:
            self._clip_task = asyncio.create_task(self._load_clips())
        try:
            async for result in self._stt.events():
                self._buffer.add(result)
                if result.is_final:
                    self._covered = max(self._covered, result.end)
                    self._finalized.set()
                self._check_floor()
                if self._open:
                    text = self._buffer.text_since(self._open.start)
                    if text:
                        self._transcript("user", self._open.id, text, final=False)
                        if self._memory:
                            self._memory.heard(text)
                            self._memory.tick(self._frames * FRAME_S)  # do not wait for the next frame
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

    # ---- mood ----

    def _feel(self, frame: np.ndarray) -> None:
        now = self._frames * FRAME_S
        # Only the user's own speech: not what comes back while she is talking.
        if self._detector.speaking and self._state == "listening" and self._open:
            self._voice.feed(frame)
        if now < self._next_tick:
            return
        self._next_tick += TICK_S
        arousal = self._voice.arousal()
        if arousal is not None and now - self._speech_at <= VOICE_FRESH_S:
            self._mood.voice(arousal, now)
        self._mood.tick(now)
        pleasure, energy, dominance = (round(v, 2) for v in self._mood.values)
        message = {
            "type": "mood", "pleasure": pleasure, "arousal": energy, "dominance": dominance,
            "affinity": round(self._mood.affinity, 2), "moved_by": self._mood.moved_by, "note": self._mood_note,
        }
        if message != self._sent_mood:
            self._sent_mood = message
            self._send(message)

    def _see(self, valence, arousal) -> None:
        numbers = all(type(v) in (int, float) and math.isfinite(v) for v in (valence, arousal))
        if self.settings.emotion_enabled and numbers:
            self._mood.face(valence, arousal, self._frames * FRAME_S)

    def _rate(self, turn: Turn, text: str) -> None:
        if self._rater is None or not self.settings.emotion_enabled or monotonic() < self._rating_blocked_until:
            return
        self._ratings_asked += 1
        turn.rating = asyncio.create_task(
            self._apply_rating(self._ratings_asked, turn, text, self.history.last_reply())
        )
        self._ratings.add(turn.rating)
        turn.rating.add_done_callback(self._ratings.discard)

    async def _apply_rating(self, number: int, turn: Turn, text: str, last_reply: str) -> None:
        """Runs beside the reply. Failing only means the mood stays as it was."""
        try:
            rating = await self._rater.rate(text, last_reply)
        except ProviderError as error:
            log.warning("%s", error.message)
            status = error.status or 0
            if 400 <= status < 500 and status != 429:
                self._ratings_rejected += 1
                if error.fatal or self._ratings_rejected >= MAX_REJECTED_RATINGS:
                    self._rater = None
                    self._mood_note = f"word ratings unavailable (HTTP {status})"
            if error.retry_after is not None:
                self._rating_blocked_until = monotonic() + max(error.retry_after, RATING_BACKOFF_S)
            return
        except Exception:
            log.exception("mood rating failed")
            return
        self._ratings_rejected = 0
        if rating and rating.moment:
            turn.clip = rating.moment
            if turn.audible or turn.finished:
                self._send_clip(turn)
        if rating and number > self._rating_applied:  # a slow older one must not win
            self._rating_applied = number
            self._mood.rate(rating)
            self._keep_affinity()

    @property
    def _clips_on(self) -> bool:
        # Only say a clip is possible if this turn will be rated: that is what sends it.
        return (
            self.settings.moments_enabled and self.settings.emotion_enabled and self._rater is not None
            and monotonic() >= self._rating_blocked_until
        )

    def _send_clip(self, turn: Turn) -> None:
        moment, turn.clip = turn.clip, None
        if not moment or not self.settings.moments_enabled:
            return
        if not moment.asked:
            if monotonic() - self._unasked_clip_at < self.settings.moment_interval_s:
                return
            self._unasked_clip_at = monotonic()
        self._send({"type": "moment", "turn_id": turn.id, "scene": moment.scene, "caption": moment.caption})

    # ---- memory ----

    def _keep_affinity(self) -> None:
        if self._memory:
            self._memory.service.store.set_affinity(self._mood.affinity)

    async def _recall_for(self, turn: Turn, text: str) -> None:
        if not self._memory:
            return
        found, turn.memory_ms = await self._memory.for_reply(text)
        turn.memory_ids = [m.id for m in found]
        turn.memories = len(found)

    def _note_turn(self, turn: Turn) -> None:
        """Hand what the user said to memory, once."""
        if not self._memory or turn.noted or not turn.user_added or turn.epoch != self._epoch or not turn.reply:
            return
        turn.noted = True
        self._memory.turn(self.history.last_reply(), turn.reply.user_text)

    def _asked(self, turn: Turn, said: str) -> None:
        """A follow-up counts as asked only once she has put a question."""
        if self._memory and turn.follow_up_ids and "?" in said:
            self._memory.asked(turn.follow_up_ids)

    async def _delete_memory(self, memory_id: int | None) -> None:
        self._epoch += 1  # from here, nothing older is kept or saved
        await self._memory.delete(memory_id)
        self.history.clear()  # or she could repeat it, or save it again
        for turn in (self._open, self._answering):
            if turn and turn.draft and turn.draft is not turn.reply:
                self._discard_draft(turn)
        if memory_id is None:
            for task in self._ratings:
                task.cancel()
            for waiting_turn in (self._open, self._answering):
                if waiting_turn:
                    waiting_turn.clip = None
            self._mood.affinity = Mood().affinity
        turn = self._answering
        if not turn or not turn.reply:
            return
        used = [*(turn.memory_ids or []), *(turn.follow_up_ids or [])]
        if self._state == "thinking":  # nothing heard yet: answer again from what is left
            self._redo(turn)
        elif self._state == "speaking" and (memory_id in used or (memory_id is None and used)):
            self._interrupt()
            waiting, self._waiting = self._waiting, None
            if waiting:
                waiting.decision = "after_cut_in"
                self._answer_turn(waiting)

    def _redo(self, turn: Turn) -> None:
        text = turn.reply.user_text
        self._stop_answer()
        self._answering = turn
        turn.reply, turn.memory_ids, turn.follow_up_ids = None, None, None
        turn.epoch, turn.noted = self._epoch, True  # her answer is kept; what was said is not saved
        self._answer = asyncio.create_task(self._answer_again(turn, text))

    async def _answer_again(self, turn: Turn, text: str) -> None:
        await self._recall_for(turn, text)
        turn.reply = self._new_reply(turn, text)
        self.history.add_user(text)
        turn.reply.timer.mark("turn_confirmed")
        await self._speak(turn)

    # ---- turn events ----

    @property
    def _draft_frames(self) -> int:
        return ceil(self.settings.draft_silence_ms / (FRAME_S * 1000))

    @property
    def _holding(self) -> bool:
        return self._answering is not None and self._answering.cut_in

    def _handle(self, event: Event) -> None:
        now = self._frames * FRAME_S
        onset = now - self._speech_frames * FRAME_S
        if event is Event.SPEECH_START:
            if self._holding:
                self._open_meanwhile(onset)
            elif self._state == "listening" and not self._open and not self._overlap:
                self._open_turn(onset)
        elif event is Event.SUSTAINED:
            if self._holding:
                self._open_meanwhile(onset)
            elif self._overlap:
                pass  # still the same sound, not yet judged
            elif self._state == "speaking":
                if not self.settings.duck_enabled:
                    self._interrupt()
                    self._open_turn(onset)
                else:
                    self._duck(onset)
            elif self._state == "thinking":
                self._take_back(onset)
            elif not self._open:
                self._open_turn(onset)
        elif event is Event.SPEECH_RESUMED:
            if self._open:
                self._drop_score(self._open)
                self._discard_draft(self._open)
        elif event is Event.DRAFT_SILENCE:
            if self._open:
                self._short_pause(self._open, now)
        elif self._overlap:  # only if the hold ran out before any judgement
            self._unduck()
        elif self._open:  # END_OF_TURN or NOISE
            if self._holding:
                self._open.speech_end, self._open.speech_end_at = self._last_speech, self._speech_at
                self._open.end = now
                self._waiting, self._open = self._open, None
            elif event is Event.END_OF_TURN:
                self._confirm(self._open, now)

    def _open_turn(self, onset: float, start: float | None = None) -> None:
        previous = self._ended
        holding = self._holding  # carrying on over a cut-in is expected, not a false end
        false_end = (
            previous is not None and not holding and not previous.wordless and not previous.cut_in
            and onset - previous.speech_end_at <= FALSE_END_WINDOW_S
        )
        if false_end:
            self._false_ends += 1
            previous.false_end = True
        if previous and not holding:
            self._write(previous)
        self._turns += 1
        self._open = Turn(self._turns, onset - LEAD_S if start is None else start, epoch=self._epoch)
        if self._memory:
            self._memory.new_utterance()

    def _open_meanwhile(self, onset: float) -> None:
        """The user carries on while Anima holds the floor: keep it for the next turn."""
        if self._open:
            return
        if self._waiting:
            self._open, self._waiting = self._waiting, None
        else:
            self._open_turn(onset, start=self._answering.end)

    def _short_pause(self, turn: Turn, now: float) -> None:
        turn.speech_end = self._last_speech
        if self._holding:
            return
        talked = self._speech_at - turn.start - LEAD_S
        patience = self.settings.cut_in_after_s
        if self.settings.emotion_enabled:
            patience = cut_in_after(self._mood, patience)
        if self.settings.cut_in_enabled and talked >= patience and not self._answering:
            turn.cut_in, turn.decision = True, "cut_in"
            self._detector.reset()  # carrying on must count as new speech
            self._confirm(turn, now)
            return
        if self.settings.draft_enabled and monotonic() >= self._no_draft_until:
            turn.draft_task = asyncio.create_task(self._draft(turn))
        if self._scorer and self.settings.smart_turn_enabled:
            length = int(min(now - turn.start, 8.0) * 16000) * 2
            audio = np.frombuffer(bytes(self._recent[-length:]), np.int16)
            self._score_task = asyncio.create_task(self._score(turn, audio))

    async def _score(self, turn: Turn, audio: np.ndarray) -> None:
        """Sets how long this pause may last. Without an answer in time, the default stands."""
        try:
            score = await asyncio.wait_for(
                asyncio.to_thread(self._scorer.score, audio), self.settings.smart_turn_timeout_ms / 1000
            )
        except TimeoutError:
            log.warning("turn scoring took too long")
            return
        except Exception:
            log.exception("turn scoring failed")
            return
        if self._open is not turn or self._detector.speaking:
            return
        finished = score > self.settings.smart_turn_threshold
        turn.score, turn.decision = round(score, 2), "finished" if finished else "unfinished"
        self._detector.set_end_silence(
            self.settings.finished_silence_ms if finished else self.settings.unfinished_silence_ms
        )
        if not finished:
            self._listening_sound(turn)

    def _drop_score(self, turn: Turn) -> None:
        if self._score_task:
            self._score_task.cancel()
            self._score_task = None
        turn.score, turn.decision = None, "silence"

    def _confirm(self, turn: Turn, now: float) -> None:
        turn.speech_end, turn.speech_end_at, turn.end = self._last_speech, self._speech_at, now
        self._open = None
        if self._score_task:
            self._score_task.cancel()
            self._score_task = None
        self._answer_turn(turn)

    def _answer_turn(self, turn: Turn) -> None:
        if self._ended and self._ended is not turn:
            self._write(self._ended)
        self._ended = self._answering = turn
        self._decision(turn, turn.decision)
        self._set_state("thinking")
        self._answer = asyncio.create_task(self._respond(turn, monotonic()))

    # ---- sounds while Anima speaks ----

    def _duck(self, onset: float) -> None:
        self._overlap = Overlap(onset, self._frames * FRAME_S)
        self._playback.gain = self.settings.duck_gain
        # Keep the detector on this sound until it has been judged: the recogniser may be slow.
        longest = max(FINALIZE_TIMEOUT_S * 1000, self.settings.duck_no_words_ms)
        self._detector.hold(longest + OVERLAP_HOLD_MARGIN_MS)

    def _unduck(self) -> None:
        self._overlap = None
        self._playback.gain = 1.0
        self._detector.hold(None)
        self._buffer.clear_before(self._frames * FRAME_S)  # "mhm" is not part of the next turn

    def _check_floor(self) -> None:
        """Judge a sound made over a reply: is the user taking the floor?"""
        stop, listening = self.settings.stop_phrases, self.settings.listening_words
        if self._holding:
            if commands_stop(self._buffer.text_since(self._answering.end), stop, listening):
                self._stop_cut_in()
            return
        overlap = self._overlap
        if not overlap:
            return
        kind = classify(self._buffer.text_since(overlap.onset - LEAD_S), stop, listening)
        silent_s = self._silent_frames * FRAME_S
        ended = self._silent_frames >= self._draft_frames
        no_words_s = self.settings.duck_no_words_ms / 1000
        # The recogniser lags: final words must reach the end of the sound, or time runs out.
        covered = self._covered >= self._speech_at - 0.1
        if kind in ("stop", "other"):
            self._yield_floor(overlap, kind)
        elif self._speech_at - overlap.onset > self.settings.duck_max_speech_ms / 1000:
            self._yield_floor(overlap, kind)
        elif not ended:
            return
        elif kind == "listening":
            if covered or silent_s >= FINALIZE_TIMEOUT_S:
                self._unduck()
        elif silent_s >= no_words_s or (covered and self._frames * FRAME_S - overlap.since >= no_words_s):
            self._unduck()

    def _yield_floor(self, overlap: Overlap, kind: str) -> None:
        self._overlap = None
        self._playback.gain = 1.0
        if self._state == "speaking" and self._answering:
            self._interrupt()
        if not self._open and not self._answering:
            self._open_turn(overlap.onset)
            self._open.after_stop = True
        self._detector.hold(None)

    def _stop_cut_in(self) -> None:
        turn = self._answering
        if turn.reply:
            self._interrupt()
        else:  # nothing said yet
            self._stop_answer()
            turn.finished = True
            self._set_state("listening")
        if self._waiting and not self._open:
            self._open, self._waiting = self._waiting, None
        elif not self._open:
            self._turns += 1
            self._open = Turn(self._turns, turn.end)
        self._open.after_stop = True
        if not self._detector.speaking and self._silent_frames >= self._draft_frames:
            self._confirm(self._open, self._frames * FRAME_S)

    # ---- listening sounds ----

    async def _load_clips(self) -> None:
        try:
            clips = await make_clips(self._tts)
            gain = self.settings.backchannel_gain
            self._clips = [(np.frombuffer(c, np.int16) * gain).astype(np.int16).tobytes() for c in clips]
        except ProviderError as error:
            log.warning("no listening sounds: %s", error.message)

    def _listening_sound(self, turn: Turn) -> None:
        now = self._frames * FRAME_S
        if (
            not self._clips or not self.settings.backchannel_enabled
            or self._speech_at - turn.start - LEAD_S < self.settings.backchannel_after_s
            or now - self._last_sound < self.settings.backchannel_interval_s
        ):
            return
        self._last_sound = now
        self._playback.play_clip(self._clips[0])
        self._decision(turn, "listening_sound")

    def _take_back(self, onset: float) -> None:
        """Speech resumed before any reply was audible: answer the whole utterance once."""
        turn = self._answering
        self._stop_answer()
        if turn.rating:
            turn.rating.cancel()  # the whole sentence is rated once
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
        if turn.epoch == self._epoch:
            self.history.add_assistant(heard)
        self._asked(turn, heard)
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
        # Done once final words cover the speech: Deepgram need not answer a Finalize,
        # and an answer to an earlier one must not end this wait.
        target = self._speech_at - 0.1
        self._outbox.put_nowait(FINALIZE)
        try:
            async with asyncio.timeout(FINALIZE_TIMEOUT_S):
                while self._covered < target:
                    self._finalized.clear()
                    await self._finalized.wait()
        except TimeoutError:
            log.warning("no final transcript within %.1fs; using what arrived", FINALIZE_TIMEOUT_S)
        return self._buffer.text_since(turn.start)

    def _new_reply(self, turn: Turn, text: str) -> Reply:
        notes = [CUT_IN_INSTRUCTION] if turn.cut_in else []
        voice = None
        if self.settings.emotion_enabled:
            notes.insert(0, describe(self._mood))
            voice = style(self._mood)
            turn.mood = [round(v, 2) for v in (*self._mood.values, self._mood.affinity)]
        if self._clips_on:
            notes.append(MOMENT_NOTE)
        if self._memory:
            found = [m for m in self._memory.service.store.all() if m.id in (turn.memory_ids or [])]
            notes += self._memory.notes(found, follow_ups=not turn.cut_in)
            turn.follow_up_ids = [] if turn.cut_in else [m.id for m in self._memory.follow_ups]
        messages = self.history.messages(text, "\n".join(notes) or None)
        reply = Reply(self._llm, self._tts, messages, TurnTimer(turn.id, turn.speech_end), voice)
        reply.on_text = lambda words: self._reply_text(turn, reply, words)
        reply.start()
        reply.task.add_done_callback(self._note_rate_limit)
        return reply

    async def _draft(self, turn: Turn) -> str:
        text = await self._final_text(turn)
        stop_only = turn.after_stop and only_stop(text, self.settings.stop_phrases)
        if text and not stop_only and monotonic() >= self._llm_blocked_until:
            await self._recall_for(turn, text)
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
                turn.wordless = True
                self._done(turn)
                return
            if turn.after_stop and only_stop(text, self.settings.stop_phrases):
                self._discard_draft(turn)  # "stop" asks for quiet, not for an answer
                self._decision(turn, "stop")
                self._transcript("user", turn.id, text, final=True)
                self._buffer.clear_before(turn.end)
                turn.wordless = True
                self._done(turn)
                return
            self._rate(turn, text)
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
                await self._recall_for(turn, text)
                self.history.pop_user()
                turn.reply = self._new_reply(turn, text)
                self.history.add_user(text)
            turn.reply.timer.speech_end = turn.speech_end
            turn.reply.timer.mark("turn_confirmed", confirmed_at)
            turn.reply.timer.mark("transcript_final", transcript_at)
        except ProviderError as error:
            await self._fail(turn, error)
            return
        except Exception:
            log.exception("reply failed")
            await self._fail(turn, ProviderError("llm", "reply failed; see the server log"))
            return
        await self._speak(turn)

    async def _speak(self, turn: Turn) -> None:
        try:
            if self._memory:
                self._send({
                    "type": "memory_used", "turn_id": turn.id,
                    "ids": turn.memory_ids or [], "waited_ms": turn.memory_ms,
                })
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
        if turn.epoch == self._epoch:
            self.history.add_assistant(turn.reply.full_text.strip())
        self._asked(turn, turn.reply.full_text)
        self._replied += 1
        self._transcript("assistant", turn.id, turn.reply.full_text.strip(), final=True)
        self._done(turn)
        self._timings(turn)

    async def _fail(self, turn: Turn, error: ProviderError) -> None:
        """Drop this turn, say why, keep the session."""
        self._playback.flush()
        if turn.reply:
            await turn.reply.cancel()
        self._note_turn(turn)  # said, even though the reply failed
        if turn.user_added:
            self.history.pop_user()
        self._error(error)
        self._done(turn)

    def _done(self, turn: Turn) -> None:
        turn.finished = True
        self._send_clip(turn)  # if she was never heard, for instance because the reply failed
        self._answering = None
        self._set_state("listening")
        waiting, self._waiting = self._waiting, None
        if waiting:
            waiting.decision = "after_cut_in"
            self._answer_turn(waiting)

    def _first_audio(self) -> None:
        turn = self._answering
        if not turn or not turn.reply:
            return
        turn.reply.timer.mark("audio_first_sent")
        turn.audible = True
        self._send_clip(turn)
        self._note_turn(turn)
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

    def _decision(self, turn: Turn, decision: str) -> None:
        silence = self._frames * FRAME_S - (self._speech_at if self._open is turn else turn.speech_end_at)
        self._send({
            "type": "turn_decision", "turn_id": turn.id, "decision": decision,
            "score": turn.score, "silence_ms": round(silence * 1000),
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
            "smart_turn": bool(self._scorer and self.settings.smart_turn_enabled),
            "decision": turn.decision, "score": turn.score,
            "emotion": self.settings.emotion_enabled, "mood": turn.mood,
            "memory_ms": turn.memory_ms, "memories_used": turn.memories,
        }))

    def _spawn(self, coroutine) -> None:
        task = asyncio.create_task(coroutine)
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def close(self) -> None:
        if self._clip_task:
            self._clip_task.cancel()
        if self._score_task:
            self._score_task.cancel()
        self._overlap = self._waiting = None
        if self._memory:
            if self._answering:
                self._note_turn(self._answering)
            self._memory.close()
        for task in self._ratings:
            task.cancel()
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
