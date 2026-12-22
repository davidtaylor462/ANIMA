import asyncio
import json
from collections.abc import AsyncIterator
from urllib.parse import urlencode

import websockets
from websockets.exceptions import ConnectionClosed, WebSocketException

from app.types import ProviderError, SttResult, Word

URL = "wss://api.deepgram.com/v1/listen"
BYTES_PER_SECOND = 32000  # 16 kHz mono s16


def parse_result(message: dict) -> SttResult | None:
    if message.get("type") != "Results":
        return None
    words = [
        Word(w.get("punctuated_word") or w["word"], w["start"], w["end"])
        for w in message["channel"]["alternatives"][0].get("words", [])
    ]
    return SttResult(words, bool(message.get("is_final")), bool(message.get("from_finalize")))


class DeepgramStt:
    def __init__(self, api_key: str, model: str, connect=websockets.connect):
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

    async def _open(self):
        try:
            self._socket = await self._connect(self._url, additional_headers=self._headers)
        except (OSError, TimeoutError, WebSocketException) as error:
            raise ProviderError("stt", f"could not reach Deepgram ({type(error).__name__})") from None
        offset = self._bytes_sent / BYTES_PER_SECOND
        self._reader = asyncio.create_task(self._read(self._socket, offset))

    async def _read(self, socket, offset: float):
        try:
            async for raw in socket:
                result = parse_result(json.loads(raw))
                if result:
                    words = [Word(w.text, w.start + offset, w.end + offset) for w in result.words]
                    self._results.put_nowait(SttResult(words, result.is_final, result.from_finalize))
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
