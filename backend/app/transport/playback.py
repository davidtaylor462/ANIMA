import asyncio
from collections.abc import Callable
from fractions import Fraction
from time import monotonic

import av
import numpy as np
from aiortc import MediaStreamTrack

SAMPLE_RATE = 48000
FRAME_SAMPLES = 960  # 20 ms
FRAME_BYTES = FRAME_SAMPLES * 2


class PlaybackTrack(MediaStreamTrack):
    """The outgoing voice: queued reply audio, silence otherwise, paced to real time."""

    kind = "audio"

    def __init__(self):
        super().__init__()
        self.samples_played = 0
        self.gain = 1.0
        self.on_first_audio: Callable[[], None] | None = None
        self._queue = bytearray()
        self._clip = bytearray()  # listening sounds: heard, never counted as the reply
        self._empty = asyncio.Event()
        self._empty.set()
        self._first = False
        self._pts = 0
        self._start: float | None = None

    def start_reply(self) -> None:
        self.flush()
        self.samples_played = 0
        self.gain = 1.0
        self._first = True

    def enqueue(self, pcm: bytes) -> None:
        if pcm:
            self._queue += pcm
            self._empty.clear()

    def play_clip(self, pcm: bytes) -> None:
        self._clip = bytearray(pcm)

    def finish_reply(self) -> None:
        pass  # drained() already covers it: the queue empties once everything has left

    def flush(self) -> None:
        self._queue.clear()
        self._clip.clear()
        self._empty.set()

    async def drained(self) -> None:
        await self._empty.wait()

    async def recv(self) -> av.AudioFrame:
        if self._start is None:
            self._start = monotonic()
        delay = self._start + self._pts / SAMPLE_RATE - monotonic()
        if delay > 0:
            await asyncio.sleep(delay)

        chunk = bytes(self._queue[:FRAME_BYTES])
        del self._queue[:FRAME_BYTES]
        if chunk:
            self.samples_played += len(chunk) // 2
            if self._first:
                self._first = False
                if self.on_first_audio:
                    self.on_first_audio()
        if not self._queue:
            self._empty.set()
        if not chunk and self._clip:
            chunk = bytes(self._clip[:FRAME_BYTES])
            del self._clip[:FRAME_BYTES]

        samples = np.frombuffer(chunk.ljust(FRAME_BYTES, b"\0"), np.int16).reshape(1, -1)
        if self.gain != 1.0:
            samples = (samples * self.gain).astype(np.int16)
        frame = av.AudioFrame.from_ndarray(samples, format="s16", layout="mono")
        frame.sample_rate = SAMPLE_RATE
        frame.pts = self._pts
        frame.time_base = Fraction(1, SAMPLE_RATE)
        self._pts += FRAME_SAMPLES
        return frame
