from types import SimpleNamespace

import groq
import httpx
import pytest

from app.emotion.rater import GroqRater
from app.emotion.state import Rating
from app.types import ProviderError


def client(content=None, error=None):
    calls = []

    async def create(**kwargs):
        calls.append(kwargs)
        if error:
            raise error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    fake.calls = calls
    return fake


async def rate(fake):
    return await GroqRater("k", "m", client=fake).rate("you are useless", "Sure.")


async def test_parses_and_clamps():
    fake = client('{"pleasure": -3, "arousal": 0.5, "dominance": 0, "warmth": -0.5}')
    assert await rate(fake) == Rating(-1.0, 0.5, 0.0, -0.5)
    assert fake.calls[0]["model"] == "m" and fake.calls[0]["response_format"] == {"type": "json_object"}
    assert "you are useless" in fake.calls[0]["messages"][-1]["content"]


@pytest.mark.parametrize("content", ["", "no", "[1]", '{"pleasure": "low"}', '{"pleasure": NaN}', None])
async def test_unreadable_output_is_no_rating(content):
    assert await rate(client(content)) is None


async def test_rate_limit_says_how_long():
    response = httpx.Response(429, headers={"retry-after": "7"}, request=httpx.Request("POST", "http://x"))
    with pytest.raises(ProviderError) as error:
        await rate(client(error=groq.RateLimitError("slow down", response=response, body=None)))
    assert error.value.retry_after == 7.0


@pytest.mark.parametrize("status, fatal", [(400, False), (401, True), (404, True), (500, False)])
async def test_says_whether_retrying_can_help(status, fatal):
    response = httpx.Response(status, request=httpx.Request("POST", "http://x"))
    with pytest.raises(ProviderError) as error:
        await rate(client(error=groq.APIStatusError("no", response=response, body=None)))
    assert error.value.status == status and error.value.fatal is fatal
