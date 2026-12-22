import asyncio
import base64

import pytest

from app.providers import tts as tts_module
from app.providers.tts import CartesiaTts
from app.types import AudioChunk, ProviderError, TtsDone, Word, WordTimes
from tests.sockets import FakeConnect, FakeSocket


def chunk(context, data=b"\x01\x00"):
    return {"type": "chunk", "context_id": context, "data": base64.b64encode(data).decode()}


def times(context, word, start, end):
    return {"type": "timestamps", "context_id": context,
            "word_timestamps": {"words": [word], "start": [start], "end": [end]}}


def make(*sockets):
    connect = FakeConnect(*sockets)
    return CartesiaTts("secret", "sonic-3.6", "voice-1", "2026-08-14", connect=connect), connect


async def take(events, n):
    return [await asyncio.wait_for(anext(events), 1) for _ in range(n)]


async def test_tts_request_and_events():
    socket = FakeSocket()
    tts, connect = make(socket)
    stream = await tts.open()
    await stream.send("Hi there, ", False)
    url, kwargs = connect.args[0]
    assert url == "wss://api.cartesia.ai/tts/websocket?cartesia_version=2026-08-14"
    assert kwargs["additional_headers"] == {"X-API-Key": "secret"}
    request = socket.sent_json[0]
    context = request.pop("context_id")
    assert request == {
        "model_id": "sonic-3.6", "transcript": "Hi there, ", "voice": {"id": "voice-1"},
        "output_format": {"container": "raw", "encoding": "pcm_s16le", "sample_rate": 48000},
        "language": "en", "continue": True, "add_timestamps": True, "max_buffer_delay_ms": 0,
    }
    for message in (chunk(context), times(context, "Hi", 0.0, 0.3), {"type": "done", "context_id": context}):
        socket.push(message)
    assert await take(stream.events(), 3) == [AudioChunk(b"\x01\x00"), WordTimes([Word("Hi", 0.0, 0.3)]), TtsDone()]
    await tts.close()


async def test_tts_late_audio_after_cancel_is_dropped():
    socket = FakeSocket()
    tts, _ = make(socket)
    a = await tts.open()
    await a.send("one ", False)
    a_id = socket.sent_json[-1]["context_id"]
    await a.cancel()
    assert socket.sent_json[-1] == {"context_id": a_id, "cancel": True}
    b = await tts.open()
    await b.send("two ", False)
    b_id = socket.sent_json[-1]["context_id"]
    socket.push(chunk(a_id))
    socket.push(chunk(b_id, b"\x02\x00"))
    assert await take(b.events(), 1) == [AudioChunk(b"\x02\x00")]
    await tts.close()


async def test_tts_reconnects_after_idle_close():
    first, second = FakeSocket(), FakeSocket()
    tts, connect = make(first, second)
    await (await tts.open()).send("Hi", True)
    await first.close()
    await asyncio.sleep(0.01)
    await (await tts.open()).send("Hi", True)
    assert connect.calls == 2 and len(second.sent) == 1
    await tts.close()


async def test_tts_rolls_to_new_context_before_expiry(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(tts_module, "monotonic", lambda: now[0])
    socket = FakeSocket()
    tts, _ = make(socket)
    stream = await tts.open()
    await stream.send("One, ", False)
    old = socket.sent_json[-1]["context_id"]
    socket.push(chunk(old, bytes(96000)))  # 1 s of audio
    events = stream.events()
    await take(events, 1)
    now[0] += 2.0
    await stream.send("two.", True)
    new = socket.sent_json[-1]["context_id"]
    assert new != old
    socket.push({"type": "done", "context_id": old})  # must not end the stream
    socket.push(times(new, "two", 0.1, 0.4))
    socket.push({"type": "done", "context_id": new})
    assert await take(events, 2) == [WordTimes([Word("two", 1.1, 1.4)]), TtsDone()]
    await tts.close()


async def test_tts_error_message_raises():
    socket = FakeSocket()
    tts, _ = make(socket)
    stream = await tts.open()
    await stream.send("Hi", True)
    socket.push({"type": "error", "context_id": socket.sent_json[-1]["context_id"], "title": "Bad voice"})
    with pytest.raises(ProviderError) as raised:
        await take(stream.events(), 1)
    assert raised.value.stage == "tts" and "Bad voice" in raised.value.message
    await tts.close()


async def test_style_goes_with_every_message_of_the_reply():
    socket = FakeSocket()
    tts = CartesiaTts("k", "m", "v", "1", connect=FakeConnect(socket))
    styled = await tts.open({"emotion": "sad", "speed": 0.9})
    await styled.send("a", False)
    await styled.send("b", True)
    plain = await tts.open()
    await plain.send("c", True)
    sent = socket.sent_json
    assert [m.get("generation_config") for m in sent] == [{"emotion": "sad", "speed": 0.9}] * 2 + [None]
    await tts.close()
