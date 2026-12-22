import asyncio
import json

import av
import numpy as np
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
from aiortc.mediastreams import AudioStreamTrack

from app.transport.peer import PeerManager


class FakeSession:
    def __init__(self, playback, send):
        self.playback, self.send = playback, send
        self.closed = False
        self.audio = b""
        self.messages = []

    async def run(self):
        await asyncio.Event().wait()

    async def feed_audio(self, pcm):
        self.audio += pcm

    async def client_message(self, message):
        self.messages.append(message)

    async def close(self):
        self.closed = True


class Tone(AudioStreamTrack):
    async def recv(self):
        frame = await super().recv()  # paced silence at 8 kHz
        t = (np.arange(frame.samples) + frame.pts) / frame.sample_rate
        samples = (8000 * np.sin(2 * np.pi * 440 * t)).astype(np.int16).reshape(1, -1)
        tone = av.AudioFrame.from_ndarray(samples, format="s16", layout="mono")
        tone.sample_rate, tone.pts, tone.time_base = frame.sample_rate, frame.pts, frame.time_base
        return tone


def manager():
    sessions = []

    def make(playback, send):
        sessions.append(FakeSession(playback, send))
        return sessions[-1]

    return PeerManager(make), sessions


async def connect(mgr):
    client = RTCPeerConnection(RTCConfiguration(iceServers=[]))
    client.addTrack(Tone())
    channel = client.createDataChannel("events")
    await client.setLocalDescription(await client.createOffer())
    answer = await mgr.offer(client.localDescription.sdp, client.localDescription.type)
    await client.setRemoteDescription(RTCSessionDescription(**answer))
    return client, channel


async def until(condition, timeout=8.0):
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.05)


async def test_audio_and_messages_flow_both_ways():
    mgr, sessions = manager()
    client = RTCPeerConnection(RTCConfiguration(iceServers=[]))
    received, heard, pullers = [], [], []
    client.addTrack(Tone())
    channel = client.createDataChannel("events")
    channel.on("message", lambda m: received.append(json.loads(m)))

    @client.on("track")
    def on_track(track):
        async def pull():
            while True:
                heard.append(int(np.abs((await track.recv()).to_ndarray()).max()))

        pullers.append(asyncio.ensure_future(pull()))

    await client.setLocalDescription(await client.createOffer())
    answer = await mgr.offer(client.localDescription.sdp, client.localDescription.type)
    await client.setRemoteDescription(RTCSessionDescription(**answer))
    session = sessions[0]
    session.send({"type": "state", "value": "listening"})  # before the channel opens: not lost
    session.playback.start_reply()
    session.playback.enqueue(np.full(48000, 8000, np.int16).tobytes())
    await until(lambda: received and len(session.audio) > 16000 and any(v > 1000 for v in heard))
    channel.send(json.dumps({"type": "client_timing", "turn_id": 1, "response_ms": 5}))
    channel.send("not json")
    await until(lambda: session.messages)
    assert received[0] == {"type": "state", "value": "listening"}
    assert np.abs(np.frombuffer(session.audio[-640:], np.int16)).mean() > 300  # 16 kHz mono tone
    pullers[0].cancel()
    await client.close()
    await mgr.close()
    assert session.closed


async def test_new_offer_closes_previous_session():
    mgr, sessions = manager()
    first, _ = await connect(mgr)
    second, _ = await connect(mgr)
    assert sessions[0].closed and not sessions[1].closed
    await first.close()
    await second.close()
    await mgr.close()
