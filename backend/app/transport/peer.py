import asyncio
import json
import logging

import av
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
from aiortc.mediastreams import MediaStreamError

from app.transport.playback import PlaybackTrack

log = logging.getLogger(__name__)


class Peer:
    """One browser connection and its session."""

    def __init__(self, make_session):
        # No STUN server: Phase 1 runs on localhost only.
        self.pc = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        self.playback = PlaybackTrack()
        self._channel = None
        self._unsent: list[str] = []
        self._tasks: list[asyncio.Task] = []
        self._closed = False
        self._closing: asyncio.Task | None = None
        self.session = make_session(self.playback, self.send)
        self.pc.on("datachannel", self._on_channel)
        self.pc.on("track", self._on_track)
        self.pc.on("connectionstatechange", self._on_state)

    def send(self, message: dict) -> None:
        data = json.dumps(message)
        if self._channel and self._channel.readyState == "open":
            self._channel.send(data)
        elif not self._closed:
            self._unsent.append(data)

    def _on_channel(self, channel) -> None:
        self._channel = channel
        for data in self._unsent:
            channel.send(data)
        self._unsent.clear()

        @channel.on("message")
        async def on_message(raw):
            try:
                message = json.loads(raw)
            except (ValueError, TypeError):
                return
            await self.session.client_message(message)

    def _on_track(self, track) -> None:
        if track.kind == "audio":
            self._tasks.append(asyncio.create_task(self._listen(track)))

    async def _listen(self, track) -> None:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        try:
            while True:
                for frame in resampler.resample(await track.recv()):
                    await self.session.feed_audio(frame.to_ndarray().tobytes())
        except MediaStreamError:
            pass
        except Exception:
            log.exception("listening stopped")
            self.send({"type": "error", "stage": "stt", "message": "listening stopped; see the server log"})

    async def _on_state(self) -> None:
        if self.pc.connectionState in ("failed", "closed") and not self._closed:
            self._closing = asyncio.create_task(self.close())

    async def answer(self, sdp: str, type_: str) -> dict:
        await self.pc.setRemoteDescription(RTCSessionDescription(sdp=sdp, type=type_))
        self.pc.addTrack(self.playback)
        await self.pc.setLocalDescription(await self.pc.createAnswer())
        self._tasks.append(asyncio.create_task(self.session.run()))
        return {"sdp": self.pc.localDescription.sdp, "type": self.pc.localDescription.type}

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        await self.session.close()
        await self.pc.close()


class PeerManager:
    """One conversation at a time: a new offer replaces the old connection."""

    def __init__(self, make_session):
        self._make_session = make_session
        self._peer: Peer | None = None
        self._lock = asyncio.Lock()

    async def offer(self, sdp: str, type: str) -> dict:
        async with self._lock:
            await self._close_current()
            peer = Peer(self._make_session)
            try:
                answer = await peer.answer(sdp, type)
            except Exception:
                await peer.close()
                raise
            self._peer = peer
            return answer

    async def _close_current(self) -> None:
        if self._peer:
            peer, self._peer = self._peer, None
            await peer.close()

    async def close(self) -> None:
        async with self._lock:
            await self._close_current()
