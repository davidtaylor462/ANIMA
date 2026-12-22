"""One conversation's use of memory: search ahead, add to the prompt, report turns."""

import asyncio
import logging
from collections.abc import Callable
from datetime import date, datetime
from time import monotonic

from app.memory.service import MemoryService
from app.memory.store import Memory

log = logging.getLogger(__name__)

SEARCH_EVERY_S = 0.3
# A search takes a few ms. A short question has no partial to search ahead of, so allow this much.
LAST_SEARCH_S = 0.05
MAX_FOLLOW_UPS = 2
MAX_SHOWN = 200


def _age(memory: Memory) -> str:
    days = (date.today() - datetime.fromisoformat(memory.updated).date()).days
    return "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"


class Recall:
    def __init__(self, service: MemoryService, send: Callable[[dict], None]):
        self.service = service
        self._send = send
        self._partial = self._searched = ""
        self._found: list[Memory] = []
        self._task: asyncio.Task | None = None
        self._searched_at = float("-inf")  # audio clock
        self.follow_ups: list[Memory] = []

    def start(self) -> None:
        self.follow_ups = self.service.store.due(date.today())[:MAX_FOLLOW_UPS]
        self.service.listeners.add(self.show)
        self.show()
        self.service.save_soon()  # anything left unread by an earlier conversation

    def close(self) -> None:
        self.service.listeners.discard(self.show)
        if self._task:
            self._task.cancel()
        self.service.save_soon()  # in the background: closing never waits for it

    def show(self) -> None:
        fields = ("id", "kind", "text", "feeling", "follow_up", "due", "updated")
        items = [{f: getattr(m, f) for f in fields} for m in self.service.store.all()[-MAX_SHOWN:]]
        self._send({"type": "memories", "items": items, "problem": self.service.problem})

    # ---- searching ahead ----

    def new_utterance(self) -> None:
        if self._task:
            self._task.cancel()
        self._partial = self._searched = ""
        self._found = []

    def heard(self, partial: str) -> None:
        self._partial = partial

    def tick(self, now: float) -> None:
        busy = self._task and not self._task.done()
        if busy or self._partial == self._searched or now - self._searched_at < SEARCH_EVERY_S:
            return
        if len(self._partial.split()) < 2:
            return
        self._searched_at = now
        self._task = asyncio.create_task(self._search(self._partial))

    async def _search(self, text: str) -> None:
        try:
            self._found = await self.service.search(text)
            self._searched = text
        except Exception:
            log.exception("memory search failed")

    async def for_reply(self, text: str) -> tuple[list[Memory], int]:
        """What is ready for this text, and the milliseconds spent waiting for it."""
        if text == self._searched:
            return self._found, 0
        started = monotonic()
        try:
            async with asyncio.timeout(LAST_SEARCH_S):
                found = await self.service.search(text)
            self._found, self._searched = found, text
        except TimeoutError:
            found = self._found  # from an earlier part of the same utterance, if any
        except Exception:
            log.exception("memory search failed")
            found = []
        return found, round((monotonic() - started) * 1000)

    # ---- the prompt ----

    def notes(self, found: list[Memory], *, follow_ups: bool = True) -> list[str]:
        notes = []
        if found:
            lines = "\n".join(f"- {m.text} (learned {_age(m)})" for m in found)
            notes.append(f"Things you remember about the user. Use them only if they help; never list them.\n{lines}")
        if follow_ups and self.follow_ups:
            lines = "\n".join(f"- {m.follow_up} (about: {m.text})" for m in self.follow_ups)
            notes.append(f"Since you last spoke, you meant to ask this. Ask it in this reply:\n{lines}")
        return notes

    def asked(self, ids: list[int]) -> None:
        self.service.store.mark_asked(ids)
        self.follow_ups = [m for m in self.follow_ups if m.id not in ids]

    def turn(self, said_before: str, user_text: str) -> None:
        if self.service.add_turn(said_before, user_text):
            self.service.save_soon()

    async def delete(self, memory_id: int | None) -> None:
        """None deletes everything."""
        self.new_utterance()
        if memory_id is None:
            self.follow_ups = []
            await self.service.delete_all()
        else:
            self.follow_ups = [m for m in self.follow_ups if m.id != memory_id]
            await self.service.delete(memory_id)
