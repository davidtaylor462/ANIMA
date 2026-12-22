"""A stand-in for a provider WebSocket: records sends, replays pushed messages."""

import asyncio
import json

from websockets.exceptions import ConnectionClosedError


class FakeSocket:
    def __init__(self, fail_on_send: int | None = None):
        self.sent: list = []
        self.closed = False
        self._inbox: asyncio.Queue = asyncio.Queue()
        self._fail_on_send = fail_on_send
        self._sends = 0

    async def send(self, data):
        self._sends += 1
        if self.closed or self._sends == self._fail_on_send:
            raise ConnectionClosedError(None, None)
        self.sent.append(data)

    @property
    def sent_json(self):
        return [json.loads(m) for m in self.sent if isinstance(m, str)]

    def push(self, message: dict):
        self._inbox.put_nowait(json.dumps(message))

    async def close(self):
        self.closed = True
        self._inbox.put_nowait(None)

    def __aiter__(self):
        return self

    async def __anext__(self):
        message = await self._inbox.get()
        if message is None:
            raise StopAsyncIteration
        return message


class FakeConnect:
    def __init__(self, *sockets: FakeSocket):
        self.sockets = list(sockets)
        self.calls = 0
        self.args: list = []

    async def __call__(self, url, **kwargs):
        self.args.append((url, kwargs))
        socket = self.sockets[self.calls]
        self.calls += 1
        return socket
