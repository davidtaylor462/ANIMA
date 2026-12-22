import re

BOUNDARY = re.compile(r"[.!?;:,]\s+")


class ClauseChunker:
    """Cuts streamed model text into clauses that can be spoken right away."""

    def __init__(self, min_chars: int = 12):
        self._min = min_chars
        self._buffer = ""

    def push(self, token: str) -> list[str]:
        self._buffer += token
        clauses = []
        start = 0
        for match in BOUNDARY.finditer(self._buffer):
            if match.end() - start >= self._min:
                clauses.append(self._buffer[start:match.end()])
                start = match.end()
        self._buffer = self._buffer[start:]
        return clauses

    def flush(self) -> str | None:
        rest, self._buffer = self._buffer, ""
        return rest if rest.strip() else None
