import asyncio
from collections.abc import Callable

from app.pipeline.chunker import ClauseChunker
from app.telemetry.turn_log import TurnTimer
from app.types import AudioChunk, Llm, Tts, TtsDone, Word, WordTimes


class Reply:
    """One answer: model to clauses to speech. Audio is held until release()."""

    def __init__(self, llm: Llm, tts: Tts, messages: list[dict[str, str]], timer: TurnTimer, style: dict | None = None):
        self._llm, self._tts, self._messages = llm, tts, messages
        self.timer = timer
        self._style = style  # how to say it
        self.user_text = messages[-1]["content"]
        self.words: list[Word] = []
        self.full_text = ""
        self.on_text: Callable[[str], None] | None = None
        self.task: asyncio.Task | None = None
        self._stream = None
        self._held: list[bytes] = []
        self._playback = None
        self._finished = False
        self._cancelled = False

    def start(self) -> None:
        self.task = asyncio.create_task(self._run())
        # A discarded draft may fail with nobody waiting; mark the exception as seen.
        self.task.add_done_callback(lambda t: t.cancelled() or t.exception())

    async def _run(self) -> None:
        chunker = ClauseChunker()
        speech: asyncio.Task | None = None
        try:
            async for token in self._llm.stream(self._messages):
                self.timer.mark("llm_first_token")
                self.full_text += token
                for clause in chunker.push(token):
                    speech = await self._speak(clause, False, speech)
                if speech and speech.done():
                    speech.result()  # surface a synthesis failure early
            rest = chunker.flush()
            if rest or speech:
                speech = await self._speak(rest or "", True, speech)
                await speech
        finally:
            if speech and not speech.done():
                speech.cancel()
        self._finished = True
        if self._playback:
            self._playback.finish_reply()

    async def _speak(self, text: str, last: bool, speech: asyncio.Task | None) -> asyncio.Task:
        self.timer.mark("first_clause")
        if self._stream is None:
            self._stream = await self._tts.open(self._style)
        await self._stream.send(text, last)
        if self.on_text:
            self.on_text(self.full_text)
        return speech or asyncio.create_task(self._collect())

    async def _collect(self) -> None:
        async for event in self._stream.events():
            if isinstance(event, AudioChunk):
                self.timer.mark("tts_first_audio")
                if self._playback:
                    self._playback.enqueue(event.pcm)
                else:
                    self._held.append(event.pcm)
            elif isinstance(event, WordTimes):
                self.words.extend(event.words)
            elif isinstance(event, TtsDone):
                return

    def release(self, playback) -> None:
        if self._cancelled:
            return
        playback.start_reply()
        self._playback = playback
        held, self._held = self._held, []
        for pcm in held:
            playback.enqueue(pcm)
        if self.on_text and self.full_text:
            self.on_text(self.full_text)
        if self._finished:
            playback.finish_reply()

    async def wait(self) -> None:
        await self.task

    def mute(self) -> None:
        """Stop feeding the speaker at once; cancel() then tears down the streams."""
        self._cancelled = True
        self._playback = None
        self._held = []

    async def cancel(self) -> None:
        self.mute()
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        if self._stream:
            await self._stream.cancel()
