import asyncio
import json
from collections.abc import AsyncIterator
from time import monotonic
from urllib.parse import urlencode

import websockets
from websockets.exceptions import ConnectionClosed, InvalidStatus, WebSocketException

from app.types import ProviderError, SttResult, Word

URL = "wss://api.deepgram.com/v1/listen"
BYTES_PER_SECOND = 32000  # 16 kHz mono s16
FIRST_RETRY_S = 0.5
MAX_RETRY_S = 10.0


def parse_result(message: dict) -> SttResult | None:
    if message.get("type") != "Results":
        return None
    words = [
        Word(w.get("punctuated_word") or w["word"], w["start"], w["end"])
        for w in message["channel"]["alternatives"][0].get("words", [])
    ]
    end = message.get("start", 0.0) + message.get("duration", 0.0)
    return SttResult(words, bool(message.get("is_final")), bool(message.get("from_finalize")), end)


class DeepgramStt:
    def __init__(self, api_key: str, model: str, connect=websockets.connect, clock=monotonic):
        query = urlencode({
            "model": model, "encoding": "linear16", "sample_rate": 16000, "channels": 1,
            "interim_results": "true", "punctuate": "true", "endpointing": "false",
        })
        self._url = f"{URL}?{query}"
        self._headers = {"Authorization": f"Token {api_key}"}
        self._connect = connect
        self._socket = None
        self._reader: asyncio.Task | None = None
        self._results: asyncio.Queue[SttResult] = asyncio.Queue()
        self._bytes_sent = 0
        self._clock = clock
        self._failure: ProviderError | None = None  # why the last connect failed
        self._retry_at = 0.0
        self._retry_delay = FIRST_RETRY_S

    async def _open(self):
        # Audio arrives every 20 ms: without a pause, an outage becomes a reconnect storm.
        if self._failure and self._clock() < self._retry_at:
            raise ProviderError("stt", self._failure.message)  # fresh: a reused one grows its traceback
        try:
            self._socket = await self._connect(self._url, additional_headers=self._headers)
        except (OSError, TimeoutError, WebSocketException) as error:
            status = error.response.status_code if isinstance(error, InvalidStatus) else None
            why = f"HTTP {status}" if status else type(error).__name__
            self._failure = ProviderError("stt", f"could not reach Deepgram ({why})")
            if status and 400 <= status < 500 and status != 429:  # our fault: retrying cannot help
                self._retry_at = float("inf")
            else:
                self._retry_at = self._clock() + self._retry_delay
                self._retry_delay = min(self._retry_delay * 2, MAX_RETRY_S)
            raise self._failure from None
        self._failure, self._retry_delay = None, FIRST_RETRY_S
        offset = self._bytes_sent / BYTES_PER_SECOND
        self._reader = asyncio.create_task(self._read(self._socket, offset))

    async def _read(self, socket, offset: float):
        try:
            async for raw in socket:
                result = parse_result(json.loads(raw))
                if result:
                    words = [Word(w.text, w.start + offset, w.end + offset) for w in result.words]
                    self._results.put_nowait(SttResult(words, result.is_final, result.from_finalize, result.end + offset))
        except ConnectionClosed:
            pass
        finally:
            if self._socket is socket:
                self._socket = None

    async def send_audio(self, pcm16k: bytes) -> None:
        try:
            await self._send(pcm16k)
        finally:
            # Sent or dropped, this audio happened: word times stay on the session's clock.
            self._bytes_sent += len(pcm16k)

    async def _send(self, pcm16k: bytes) -> None:
        for _ in range(2):
            if self._socket is None:
                await self._open()
            try:
                await self._socket.send(pcm16k)
                return
            except ConnectionClosed:
                self._socket = None
        raise ProviderError("stt", "Deepgram closed the connection")

    async def finalize(self) -> None:
        if self._socket is None:
            return
        try:
            await self._socket.send(json.dumps({"type": "Finalize"}))
        except ConnectionClosed:
            self._socket = None

    async def events(self) -> AsyncIterator[SttResult]:
        while True:
            yield await self._results.get()

    async def close(self) -> None:
        socket, self._socket = self._socket, None
        if socket is not None:
            try:
                await socket.send(json.dumps({"type": "CloseStream"}))
            except ConnectionClosed:
                pass
            await socket.close()
        if self._reader:
            self._reader.cancel()
