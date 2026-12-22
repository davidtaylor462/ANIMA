import asyncio

import pytest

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
    stt = DeepgramStt("k", "nova-3", connect=flaky)
    with pytest.raises(ProviderError):
        await stt.send_audio(bytes(32000))
    flaky.fail = False
    await stt.send_audio(bytes(32000))
    socket.push(results("hi", 0.0, 0.2))
    result = await asyncio.wait_for(anext(stt.events()), 1)
    assert result.words == [Word("hi", 1.0, 1.2)]
    await stt.close()
