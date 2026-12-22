from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Word:
    text: str
    start: float  # seconds
    end: float


@dataclass(frozen=True)
class SttResult:
    words: list[Word]
    is_final: bool
    from_finalize: bool
    end: float = 0.0  # seconds of audio this result covers


@dataclass(frozen=True)
class AudioChunk:
    pcm: bytes  # 48 kHz mono s16


@dataclass(frozen=True)
class WordTimes:
    words: list[Word]  # relative to this context's first sample


@dataclass(frozen=True)
class TtsDone:
    pass


class ProviderError(Exception):
    def __init__(self, stage: str, message: str, retry_after: float | None = None, status: int | None = None):
        super().__init__(message)
        self.status = status  # HTTP status, when the provider answered with one
        self.stage = stage
        self.message = message
        self.retry_after = retry_after

    @property
    def fatal(self) -> bool:
        """The key or the model is wrong: asking again cannot help."""
        return self.status in (401, 403, 404)


class Stt(Protocol):
    async def send_audio(self, pcm16k: bytes) -> None: ...
    async def finalize(self) -> None: ...
    def events(self) -> AsyncIterator[SttResult]: ...
    async def close(self) -> None: ...


class Llm(Protocol):
    def stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]: ...


class TtsStream(Protocol):
    async def send(self, text: str, last: bool) -> None: ...
    def events(self) -> AsyncIterator[AudioChunk | WordTimes | TtsDone]: ...
    async def cancel(self) -> None: ...


class Tts(Protocol):
    async def open(self, style: dict | None = None) -> TtsStream: ...
    async def close(self) -> None: ...
