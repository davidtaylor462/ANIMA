"""One per server: finds memories, saves new ones in the background, deletes."""

import asyncio
import logging
from collections.abc import Callable
from datetime import date
from time import monotonic

from app.memory.store import Memory, MemoryStore
from app.types import ProviderError

log = logging.getLogger(__name__)

DUPLICATE = 0.9
MAX_UNREAD = 50
RELATED = 10
CLOSE_TIMEOUT_S = 5.0


class MemoryService:
    def __init__(self, store: MemoryStore, embedder, extractor, *, threshold: float, top_k: int, save_every: int):
        self.store, self.embedder, self.extractor = store, embedder, extractor
        self._threshold, self._top_k, self._save_every = threshold, top_k, save_every
        self.listeners: set[Callable[[], None]] = set()
        self.problem = ""  # why saving stopped, for the inspector
        self._unread: list[tuple[str, str]] = []  # held in memory only, never written
        self._forgotten = 0  # bumped by deletes: a save in flight must then discard its result
        self._blocked_until = 0.0
        self._lock = asyncio.Lock()
        self._saves: set[asyncio.Task] = set()

    async def search(self, text: str) -> list[Memory]:
        return await asyncio.to_thread(self._search, text, self._top_k)

    def _search(self, text: str, k: int) -> list[Memory]:
        return self.store.search(self.embedder.embed(text), k, self._threshold)

    def add_turn(self, said_before: str, user_text: str) -> bool:
        """True when enough turns are unread to be worth a request."""
        self._unread = [*self._unread, (said_before, user_text)][-MAX_UNREAD:]
        return len(self._unread) >= self._save_every

    def save_soon(self) -> None:
        task = asyncio.create_task(self.save())
        self._saves.add(task)
        task.add_done_callback(self._saves.discard)

    async def save(self) -> None:
        async with self._lock:
            if not self._unread or self.extractor is None or monotonic() < self._blocked_until:
                return
            batch, forgotten = list(self._unread), self._forgotten
            try:
                related = await asyncio.to_thread(self._related, batch)
                changes = await self.extractor.extract(batch, related, date.today())
                vectors = await asyncio.to_thread(lambda: [self.embedder.embed(c.text) for c in changes])
                if forgotten != self._forgotten:
                    return
                # On the loop, with no await since the check: a delete cannot land in between.
                self._apply(changes, vectors, {m.id for m in related})
            except ProviderError as error:
                log.warning("%s", error.message)
                if error.retry_after is not None:
                    self._blocked_until = monotonic() + error.retry_after
                if error.fatal:
                    self.extractor = None
                    self.problem = f"new memories are not being saved (HTTP {error.status})"
                    self._changed()
                return
            except Exception:
                log.exception("saving memories failed")
                return
            del self._unread[: len(batch)]
            if changes:
                self._changed()

    def _related(self, batch) -> list[Memory]:
        found = {m.id: m for _, user in batch for m in self._search(user, self._top_k)}
        return list(found.values())[:RELATED]

    def _apply(self, changes, vectors, shown: set[int]) -> None:
        for change, vector in zip(changes, vectors):
            target = change.id if change.id in shown else None
            if target is None:
                nearest = self.store.nearest(vector)
                if nearest and nearest[1] > DUPLICATE:
                    target = nearest[0].id
            fields = (change.kind, change.text, change.feeling, change.follow_up, change.due, vector)
            if target is None:
                self.store.add(*fields)
            else:
                self.store.update(target, *fields)

    async def delete(self, memory_id: int) -> None:
        self._forget_unread()
        await asyncio.to_thread(self.store.delete, memory_id)
        self._changed()

    async def delete_all(self) -> None:
        self._forget_unread()
        await asyncio.to_thread(self.store.delete_all)
        self._changed()

    def _forget_unread(self) -> None:
        self._forgotten += 1
        self._unread.clear()

    def _changed(self) -> None:
        for listener in list(self.listeners):
            listener()

    async def close(self) -> None:
        """Server shutdown: one last try, without hanging."""
        self.save_soon()
        _, late = await asyncio.wait(self._saves, timeout=CLOSE_TIMEOUT_S)
        for task in late:
            task.cancel()
