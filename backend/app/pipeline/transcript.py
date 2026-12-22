from app.types import SttResult, Word


class TranscriptBuffer:
    """Final words plus the current interim guess, on the session's audio clock."""

    def __init__(self):
        self._final: list[Word] = []
        self._interim: list[Word] = []

    def add(self, result: SttResult) -> None:
        if result.is_final:
            self._final.extend(result.words)
            self._interim = []
        else:
            self._interim = list(result.words)

    def text_since(self, t: float) -> str:
        return " ".join(w.text for w in self._final + self._interim if w.end >= t)

    def clear_before(self, t: float) -> None:
        self._final = [w for w in self._final if w.end >= t]
        self._interim = [w for w in self._interim if w.end >= t]
