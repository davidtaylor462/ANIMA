import asyncio
import json
from pathlib import Path
from time import monotonic


class TurnTimer:
    MARKS = (
        "turn_confirmed", "transcript_final", "llm_first_token",
        "first_clause", "tts_first_audio", "audio_first_sent",
    )

    def __init__(self, turn_id: int, speech_end: float):
        self.turn_id = turn_id
        self.speech_end = speech_end
        self._marks: dict[str, float] = {}

    def mark(self, name: str, at: float | None = None) -> None:
        self._marks.setdefault(name, monotonic() if at is None else at)

    def stages(self) -> dict[str, int]:
        return {n: round((self._marks[n] - self.speech_end) * 1000) for n in self.MARKS if n in self._marks}


class TurnLog:
    def __init__(self, path: str):
        self._path = Path(path)

    async def write(self, record: dict) -> None:
        await asyncio.to_thread(self._append, json.dumps(record) + "\n")

    def _append(self, line: str) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a") as file:
            file.write(line)
