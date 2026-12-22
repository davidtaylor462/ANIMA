from app.types import Word

SYSTEM_PROMPT = (
    "You are Anima, a companion. Reply in one to three short spoken sentences. No markdown, lists or emoji."
)


def heard_text(words: list[Word], samples_played: int, buffer_ms: int) -> str:
    """The words the listener has actually heard: audio sent, less what the browser still buffers."""
    heard = max(0.0, samples_played / 48000 - buffer_ms / 1000)
    return " ".join(w.text for w in words if w.end <= heard)


class History:
    def __init__(self):
        self._turns: list[dict[str, str]] = []

    def add_user(self, text: str) -> None:
        self._turns.append({"role": "user", "content": text})

    def add_assistant(self, text: str) -> None:
        if text:
            self._turns.append({"role": "assistant", "content": text})

    def clear(self) -> None:
        self._turns.clear()

    def last_reply(self) -> str:
        return next((t["content"] for t in reversed(self._turns) if t["role"] == "assistant"), "")

    def pop_user(self) -> str:
        if self._turns and self._turns[-1]["role"] == "user":
            return self._turns.pop()["content"]
        return ""

    def messages(self, pending_user: str | None = None, instruction: str | None = None) -> list[dict[str, str]]:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, *self._turns]
        if instruction:  # before the user's words, so those stay the last message
            messages.append({"role": "system", "content": instruction})
        if pending_user:
            messages.append({"role": "user", "content": pending_user})
        return messages
