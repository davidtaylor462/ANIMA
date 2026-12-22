from enum import Enum, auto
from math import ceil

START_PROBABILITY = 0.5
CONTINUE_PROBABILITY = 0.35


class Event(Enum):
    SPEECH_START = auto()
    SUSTAINED = auto()
    DRAFT_SILENCE = auto()
    SPEECH_RESUMED = auto()
    END_OF_TURN = auto()
    NOISE = auto()


class TurnDetector:
    """Turns per-frame speech probabilities into turn events."""

    FRAME_MS = 32

    def __init__(self, draft_silence_ms: int, end_silence_ms: int, barge_in_ms: int, min_speech_ms: int = 96):
        self._draft = ceil(draft_silence_ms / self.FRAME_MS)
        self._end = ceil(end_silence_ms / self.FRAME_MS)
        self._sustain = ceil(barge_in_ms / self.FRAME_MS)
        self._min = ceil(min_speech_ms / self.FRAME_MS)
        self._reset()

    def _reset(self) -> None:
        self._speaking = False
        self._heard = False  # any speech since the last reset
        self._started = False
        self._drafted = False
        self._speech = 0
        self._silence = 0

    @property
    def speaking(self) -> bool:
        return self._speaking

    def feed(self, probability: float) -> list[Event]:
        threshold = CONTINUE_PROBABILITY if self._speaking else START_PROBABILITY
        self._speaking = probability >= threshold
        return self._speech_frame() if self._speaking else self._silent_frame()

    def _speech_frame(self) -> list[Event]:
        events: list[Event] = []
        self._heard = True
        self._silence = 0
        self._speech += 1
        if self._drafted:
            self._drafted = False
            events.append(Event.SPEECH_RESUMED)
        if not self._started and self._speech >= self._min:
            self._started = True
            events.append(Event.SPEECH_START)
        if self._speech == self._sustain:
            events.append(Event.SUSTAINED)
        return events

    def _silent_frame(self) -> list[Event]:
        if not self._heard:
            return []
        self._speech = 0
        self._silence += 1
        events: list[Event] = []
        if self._started and self._silence == self._draft:
            self._drafted = True
            events.append(Event.DRAFT_SILENCE)
        if self._silence >= self._end:
            events.append(Event.END_OF_TURN if self._started else Event.NOISE)
            self._reset()
        return events
