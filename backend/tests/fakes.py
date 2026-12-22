"""Fakes for the providers and the audio output, plus a driver for the session."""

import asyncio
import time
from collections import deque

import numpy as np

from app.config import Settings
from app.pipeline.session import Session
from app.telemetry.turn_log import TurnLog
from app.types import AudioChunk, SttResult, TtsDone, Word, WordTimes

FRAME_BYTES = 1024


class FakeVad:
    def __init__(self):
        self.script: deque[float] = deque()

    def probability(self, frame: np.ndarray) -> float:
        return self.script.popleft() if self.script else 0.0


class FakeStt:
    def __init__(self):
        self.texts: deque[str] = deque()
        self.results: asyncio.Queue = asyncio.Queue()
        self.bytes = 0
        self.stall = False  # True: finalize never answers
        self.delay = 0  # frames of audio before a Finalize is answered
        self.late: list = []  # (due byte count, result)
        self.spoke_until = 0.0  # words end where the speech did, as real word times do

    def queue(self, text: str):
        self.texts.append(text)

    async def send_audio(self, pcm):
        self.bytes += len(pcm)
        while self.late and self.bytes >= self.late[0][0]:
            self.results.put_nowait(self.late.pop(0)[1])

    async def finalize(self):
        if self.stall:
            return
        now = self.bytes / 32000
        text = self.texts.popleft() if self.texts else ""
        end = min(now, self.spoke_until)
        words = [Word(w, end - 0.1, end) for w in text.split()]
        result = SttResult(words, True, True, now)
        if self.delay:
            self.late.append((self.bytes + self.delay * FRAME_BYTES, result))
        else:
            self.results.put_nowait(result)

    async def events(self):
        while True:
            yield await self.results.get()

    async def close(self):
        pass


class FakeLlm:
    def __init__(self):
        self.calls: list = []
        self.tokens = ["Sure."]
        self.stall = False
        self.hang_after_tokens = False
        self.error = None

    def fail_once(self, error):
        self.error = error

    async def stream(self, messages):
        self.calls.append(messages)
        if self.stall:
            await asyncio.Event().wait()
        if self.error:
            error, self.error = self.error, None
            raise error
        for token in self.tokens:
            yield token
        if self.hang_after_tokens:
            await asyncio.Event().wait()


class FakeTtsStream:
    def __init__(self, words, finish):
        self.words, self.finish = words, finish
        self.queue: asyncio.Queue = asyncio.Queue()
        self.sent: list = []
        self.cancelled = False

    def emit(self, item):
        self.queue.put_nowait(item)

    async def send(self, text, last):
        self.sent.append((text, last))
        if last:
            if self.words:
                self.emit(WordTimes(self.words))
            self.emit(AudioChunk(b"\x01\x00" * 960))
            if self.finish:
                self.emit(TtsDone())

    async def events(self):
        while True:
            item = await self.queue.get()
            yield item
            if isinstance(item, TtsDone):
                return

    async def cancel(self):
        self.cancelled = True


class FakeTts:
    def __init__(self):
        self.streams: list[FakeTtsStream] = []
        self.styles: list = []
        self.words: list[Word] = []
        self.finish = True

    async def open(self, style=None):
        self.styles.append(style)
        self.streams.append(FakeTtsStream(self.words, self.finish))
        return self.streams[-1]

    async def close(self):
        pass


class FakeScorer:
    def __init__(self, value=0.9):
        self.value = value
        self.delay = 0.0
        self.error = None
        self.audio: list[int] = []  # samples scored, per call

    def score(self, pcm):
        self.audio.append(len(pcm))
        time.sleep(self.delay)
        if self.error:
            raise self.error
        return self.value


class FakeRater:
    def __init__(self, rating=None):
        self.rating = rating
        self.error = None
        self.stall = False
        self.calls: list[tuple[str, str]] = []

    async def rate(self, user_text, last_reply):
        self.calls.append((user_text, last_reply))
        if self.stall:
            await asyncio.Event().wait()
        if self.error:
            raise self.error
        return self.rating


class FakePlayback:
    def __init__(self):
        self.gain = 1.0
        self.clips: list[bytes] = []
        self.samples_played = 0
        self.audio = b""
        self.audio_after_flush = b""
        self.flushed = False
        self.hold = False  # True: the reply is still playing
        self.on_first_audio = None
        self._first = True

    def play_clip(self, pcm):
        self.clips.append(pcm)

    def start_reply(self):
        self.gain = 1.0
        self.samples_played = 0
        self._first = True

    def enqueue(self, pcm):
        self.audio += pcm
        if self.flushed:
            self.audio_after_flush += pcm
        if self._first and self.on_first_audio:
            self._first = False
            self.on_first_audio()

    def finish_reply(self):
        pass

    def flush(self):
        self.flushed = True

    async def drained(self):
        while self.hold:
            await asyncio.sleep(0.005)


async def settle():
    for _ in range(5):
        await asyncio.sleep(0.005)


class Driver:
    def __init__(self, tmp_path, vad=None, scorer=None, rater=None, memory=None, **overrides):
        settings = Settings(
            _env_file=None, deepgram_api_key="x", groq_api_key="x", cartesia_api_key="x", **overrides
        )
        self.vad = vad or FakeVad()
        self.stt, self.llm, self.tts, self.playback = FakeStt(), FakeLlm(), FakeTts(), FakePlayback()
        self.sent: list[dict] = []
        self.fed = 0  # frames
        self.log_path = tmp_path / "turns.jsonl"
        self.session = Session(
            settings, self.vad, self.stt, self.llm, self.tts, self.playback,
            self.sent.append, TurnLog(str(self.log_path)), scorer=scorer, rater=rater, memory=memory,
        )
        self.task = asyncio.create_task(self.session.run())

    async def _frames(self, probability, count):
        self.vad.script.extend([probability] * count)
        self.fed += count
        if probability > 0.5:
            self.stt.spoke_until = self.fed * 0.032
        await self.session.feed_audio(bytes(FRAME_BYTES * count))
        await settle()

    async def live(self, probability, frames):
        """One frame at a time, as a real call does, so replies can arrive mid-sound."""
        for _ in range(frames):
            self.vad.script.append(probability)
            self.fed += 1
            if probability > 0.5:
                self.stt.spoke_until = self.fed * 0.032
            await self.session.feed_audio(bytes(FRAME_BYTES))
            for _ in range(5):
                await asyncio.sleep(0)
        await settle()

    async def speak(self, frames):
        await self._frames(0.9, frames)

    async def silence(self, frames):
        await self._frames(0.0, frames)

    def hear(self, text):
        """The recogniser reports words for the audio just sent."""
        now = self.stt.bytes / 32000
        words = [Word(w, now - 0.1, now) for w in text.split()]
        self.stt.results.put_nowait(SttResult(words, False, False))

    def decisions(self):
        return [m["decision"] for m in self.of("turn_decision")]

    async def say(self, text):
        self.stt.queue(text)
        await self.speak(10)
        await self.silence(10)

    def roles(self):
        return [m["role"] for m in self.session.history.messages()][1:]

    def last(self):
        return self.session.history.messages()[-1]["content"]

    def of(self, kind):
        return [m for m in self.sent if m["type"] == kind]

    async def close(self):
        await self.session.close()
        self.task.cancel()
