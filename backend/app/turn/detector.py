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
        self.reset()

    def reset(self) -> None:
        """Forget the current utterance."""
        self._speaking = False
        self._override: int | None = None  # end silence for the current pause
        self._hold: int | None = None  # end silence until released, whatever is said
        self._heard = False  # any speech since the last reset
        self._started = False
        self._drafted = False
        self._speech = 0
        self._silence = 0

    def set_end_silence(self, ms: int | None) -> None:
        """Wait this long instead, for the current pause only. None restores the default."""
        self._override = None if ms is None else ceil(ms / self.FRAME_MS)

    def hold(self, ms: int | None) -> None:
        """Keep the utterance open at least this long after speech, until released with None."""
        self._hold = None if ms is None else ceil(ms / self.FRAME_MS)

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
        self._override = None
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
        end = self._end if self._override is None else self._override
        if self._silence >= max(end, self._hold or 0):
            events.append(Event.END_OF_TURN if self._started else Event.NOISE)
            self.reset()
        return events
