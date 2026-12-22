import asyncio
import base64
import json
import uuid
from collections.abc import AsyncIterator
from time import monotonic

import websockets
from websockets.exceptions import ConnectionClosed, WebSocketException

from app.types import AudioChunk, ProviderError, TtsDone, Word, WordTimes

URL = "wss://api.cartesia.ai/tts/websocket"
SAMPLE_RATE = 48000
FIRST_AUDIO_TIMEOUT_S = 5.0
NEXT_AUDIO_TIMEOUT_S = 10.0
# Cartesia drops a context 1 s after its last audio; move on a little before that.
CONTEXT_IDLE_LIMIT_S = 0.8


class CartesiaStream:
    """One reply's speech. Usually one Cartesia context; more if it went idle."""

    def __init__(self, tts: "CartesiaTts", style: dict | None = None):
        self._tts = tts
        self._style = {"generation_config": style} if style else {}
        self.queue: asyncio.Queue = asyncio.Queue()
        self.offsets: dict[str, float] = {}  # context id -> seconds of audio before it
        self.context_id = ""
        self.samples = 0
        self.last_audio: float | None = None
        self._new_context()

    def _new_context(self) -> None:
        self.context_id = str(uuid.uuid4())
        self.offsets[self.context_id] = self.samples / SAMPLE_RATE
        self.last_audio = None
        self._tts.streams[self.context_id] = self

    async def send(self, text: str, last: bool) -> None:
        if self.last_audio is not None and monotonic() - self.last_audio > CONTEXT_IDLE_LIMIT_S:
            self._new_context()
        await self._tts.send({
            "model_id": self._tts.model, "transcript": text, "voice": {"id": self._tts.voice_id},
            "output_format": {"container": "raw", "encoding": "pcm_s16le", "sample_rate": SAMPLE_RATE},
            "language": "en", "context_id": self.context_id, "continue": not last,
            "add_timestamps": True, "max_buffer_delay_ms": 0, **self._style,
        })

    async def events(self) -> AsyncIterator[AudioChunk | WordTimes | TtsDone]:
        timeout = FIRST_AUDIO_TIMEOUT_S
        while True:
            try:
                item = await asyncio.wait_for(self.queue.get(), timeout)
            except TimeoutError:
                raise ProviderError("tts", "Cartesia timed out") from None
            if isinstance(item, ProviderError):
                raise item
            if isinstance(item, AudioChunk):
                timeout = NEXT_AUDIO_TIMEOUT_S
            yield item
            if isinstance(item, TtsDone):
                self._forget()
                return

    def _forget(self) -> None:
        for context_id in self.offsets:
            self._tts.streams.pop(context_id, None)

    async def cancel(self) -> None:
        self._forget()  # anything still arriving for these contexts is dropped
        await self._tts.send_if_open({"context_id": self.context_id, "cancel": True})


class CartesiaTts:
    def __init__(self, api_key: str, model: str, voice_id: str, version: str, connect=websockets.connect):
        self.model = model
        self.voice_id = voice_id
        self.streams: dict[str, CartesiaStream] = {}
        self._url = f"{URL}?cartesia_version={version}"
        self._headers = {"X-API-Key": api_key}
        self._connect = connect
        self._socket = None
        self._reader: asyncio.Task | None = None
        self._lock = asyncio.Lock()

    async def _ensure_socket(self):
        async with self._lock:
            if self._socket is None:
                try:
                    self._socket = await self._connect(self._url, additional_headers=self._headers)
                except (OSError, TimeoutError, WebSocketException) as error:
                    raise ProviderError("tts", f"could not reach Cartesia ({type(error).__name__})") from None
                self._reader = asyncio.create_task(self._read(self._socket))
            return self._socket

    async def open(self, style: dict | None = None) -> CartesiaStream:
        await self._ensure_socket()
        return CartesiaStream(self, style)

    async def send(self, message: dict) -> None:
        for _ in range(2):
            socket = await self._ensure_socket()
            try:
                await socket.send(json.dumps(message))
                return
            except ConnectionClosed:
                self._socket = None
        raise ProviderError("tts", "Cartesia closed the connection")

    async def send_if_open(self, message: dict) -> None:
        if self._socket is None:
            return
        try:
            await self._socket.send(json.dumps(message))
        except ConnectionClosed:
            self._socket = None

    async def _read(self, socket):
        try:
            async for raw in socket:
                self._route(json.loads(raw))
        except ConnectionClosed:
            pass
        finally:
            if self._socket is socket:
                self._socket = None

    def _route(self, message: dict) -> None:
        context_id = message.get("context_id")
        kind = message.get("type")
        stream = self.streams.get(context_id)
        if kind == "error":
            error = ProviderError("tts", str(message.get("title") or message.get("message") or "Cartesia error"))
            for target in [stream] if stream else ([] if context_id else set(self.streams.values())):
                target.queue.put_nowait(error)
        elif stream is None:
            return
        elif kind == "chunk":
            pcm = base64.b64decode(message.get("data", ""))
            if pcm:
                stream.samples += len(pcm) // 2
                stream.last_audio = monotonic()
                stream.queue.put_nowait(AudioChunk(pcm))
        elif kind == "timestamps":
            stamps = message["word_timestamps"]
            offset = stream.offsets[context_id]
            stream.queue.put_nowait(WordTimes([
                Word(text, round(start + offset, 3), round(end + offset, 3))
                for text, start, end in zip(stamps["words"], stamps["start"], stamps["end"])
            ]))
        elif kind == "done" and context_id == stream.context_id:
            stream.queue.put_nowait(TtsDone())

    async def close(self) -> None:
        socket, self._socket = self._socket, None
        if socket is not None:
            await socket.close()
        if self._reader:
            self._reader.cancel()
