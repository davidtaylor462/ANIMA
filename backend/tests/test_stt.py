import asyncio

import pytest
from websockets.datastructures import Headers
from websockets.exceptions import InvalidStatus
from websockets.http11 import Response

from app.providers.stt import DeepgramStt, parse_result
from app.types import ProviderError, SttResult, Word
from tests.sockets import FakeConnect, FakeSocket


def results(word, start, end, **extra):
    return {"type": "Results", "is_final": True, "channel": {"alternatives": [
        {"transcript": word, "words": [{"word": word, "start": start, "end": end}]}]}, **extra}


def test_parse_prefers_punctuated():
    r = parse_result({"type": "Results", "is_final": True, "from_finalize": True, "channel": {"alternatives": [
        {"transcript": "Hi.", "words": [{"word": "hi", "punctuated_word": "Hi.", "start": 1.0, "end": 1.2}]}]}})
    assert r == SttResult([Word("Hi.", 1.0, 1.2)], True, True)


def test_parse_ignores_other_messages():
    assert parse_result({"type": "Metadata"}) is None


async def test_connects_with_model_and_token():
    connect = FakeConnect(FakeSocket())
    stt = DeepgramStt("secret", "nova-3", connect=connect)
    await stt.send_audio(bytes(640))
    url, kwargs = connect.args[0]
    assert "model=nova-3" in url and "sample_rate=16000" in url and "endpointing=false" in url
    assert kwargs["additional_headers"] == {"Authorization": "Token secret"}
    await stt.finalize()
    assert connect.sockets[0].sent_json == [{"type": "Finalize"}]
    await stt.close()


async def test_reconnects_after_socket_closes():
    first, second = FakeSocket(fail_on_send=2), FakeSocket()
    connect = FakeConnect(first, second)
    stt = DeepgramStt("k", "nova-3", connect=connect)
    await stt.send_audio(bytes(32000))
    await stt.send_audio(bytes(32000))
    assert connect.calls == 2 and second.sent == [bytes(32000)]
    second.push(results("hi", 0.5, 0.7))
    result = await asyncio.wait_for(anext(stt.events()), 1)
    assert result.words == [Word("hi", 1.5, 1.7)]  # still on the session clock
    await stt.close()


async def test_connect_failure_is_a_provider_error():
    async def refuse(url, **kwargs):
        raise OSError("no route")

    with pytest.raises(ProviderError) as error:
        await DeepgramStt("k", "nova-3", connect=refuse).send_audio(bytes(640))
    assert error.value.stage == "stt"


async def test_audio_dropped_in_an_outage_still_advances_the_clock():
    socket = FakeSocket()

    async def flaky(url, **kwargs):
        if flaky.fail:
            raise OSError("down")
        return socket

    flaky.fail = True
    now = [0.0]
    stt = DeepgramStt("k", "nova-3", connect=flaky, clock=lambda: now[0])
    with pytest.raises(ProviderError):
        await stt.send_audio(bytes(32000))
    flaky.fail = False
    now[0] = 1.0  # past the retry pause
    await stt.send_audio(bytes(32000))
    socket.push(results("hi", 0.0, 0.2))
    result = await asyncio.wait_for(anext(stt.events()), 1)
    assert result.words == [Word("hi", 1.0, 1.2)]
    await stt.close()


async def test_failed_connects_back_off():
    now = [0.0]
    calls = []

    async def refuse(url, **kwargs):
        calls.append(now[0])
        raise OSError("down")

    stt = DeepgramStt("k", "nova-3", connect=refuse, clock=lambda: now[0])
    for _ in range(100):  # two seconds of audio
        with pytest.raises(ProviderError):
            await stt.send_audio(bytes(640))
        now[0] += 0.02
    assert len(calls) == 3  # at 0, 0.5 and 1.5 s


async def test_rejected_key_is_not_retried_and_says_why():
    now = [0.0]
    calls = []

    async def reject(url, **kwargs):
        calls.append(1)
        raise InvalidStatus(Response(401, "Unauthorized", Headers()))

    stt = DeepgramStt("k", "nova-3", connect=reject, clock=lambda: now[0])
    for _ in range(3):
        with pytest.raises(ProviderError) as error:
            await stt.send_audio(bytes(640))
        now[0] += 60
    assert len(calls) == 1 and "HTTP 401" in error.value.message


def test_parse_reports_how_far_the_audio_is_covered():
    message = results("hi", 1.0, 1.2) | {"start": 1.0, "duration": 0.5}
    assert parse_result(message).end == 1.5


async def test_dropped_audio_does_not_grow_a_traceback():
    async def refuse(url, **kwargs):
        raise InvalidStatus(Response(401, "Unauthorized", Headers()))

    stt = DeepgramStt("k", "nova-3", connect=refuse)
    depths = []
    for _ in range(50):
        with pytest.raises(ProviderError) as error:
            await stt.send_audio(bytes(640))
        depth, trace = 0, error.value.__traceback__
        while trace:
            depth, trace = depth + 1, trace.tb_next
        depths.append(depth)
    assert depths[-1] == depths[1]
