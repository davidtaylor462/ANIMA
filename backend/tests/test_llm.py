from types import SimpleNamespace

import groq
import httpx
import pytest

from app.providers.llm import GroqLlm
from app.types import ProviderError

MSGS = [{"role": "user", "content": "hi"}]


def chunk(content):
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=content))])


class FakeClient:
    def __init__(self, contents=(), error=None):
        self.kwargs = None
        self.contents, self.error = contents, error
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def create(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error

        async def stream():
            for content in self.contents:
                yield chunk(content)

        return stream()


async def test_llm_requests_low_effort_without_reasoning():
    fake = FakeClient(["Hel", None, "", "lo"])
    llm = GroqLlm("k", "openai/gpt-oss-20b", "low", client=fake)
    assert [t async for t in llm.stream(MSGS)] == ["Hel", "lo"]
    assert fake.kwargs["reasoning_effort"] == "low" and fake.kwargs["include_reasoning"] is False
    assert fake.kwargs["stream"] is True and fake.kwargs["messages"] == MSGS


async def test_llm_429_carries_retry_after():
    response = httpx.Response(429, headers={"retry-after": "7"}, request=httpx.Request("POST", "http://test"))
    error = groq.RateLimitError("slow down", response=response, body=None)
    llm = GroqLlm("k", "m", "low", client=FakeClient(error=error))
    with pytest.raises(ProviderError) as raised:
        [t async for t in llm.stream(MSGS)]
    assert (raised.value.stage, raised.value.retry_after) == ("llm", 7.0)
