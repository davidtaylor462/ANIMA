"""A word-overlap embedder and a scripted extractor."""

import re
import zlib

import numpy as np

from app.memory.extract import Change


class FakeEmbedder:
    def __init__(self):
        self.calls: list[str] = []
        self.delay = 0.0

    def embed(self, text):
        import time

        time.sleep(self.delay)
        self.calls.append(text)
        v = np.zeros(64, np.float32)
        for word in re.findall(r"[a-z]+", text.lower()):
            v[zlib.crc32(word.encode()) % 64] += 1
        n = np.linalg.norm(v)
        return v / n if n else v


class FakeExtractor:
    def __init__(self, *changes: Change):
        self.changes = list(changes)
        self.error = None
        self.gate = None  # an asyncio.Event to hold the answer back
        self.calls: list = []

    async def extract(self, turns, existing, today):
        self.calls.append((list(turns), list(existing), today))
        if self.gate:
            await self.gate.wait()
        if self.error:
            raise self.error
        return self.changes
