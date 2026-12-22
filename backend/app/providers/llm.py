import asyncio
from collections.abc import AsyncIterator

import groq

from app.types import ProviderError

TOKEN_TIMEOUT_S = 5.0


class GroqLlm:
    def __init__(self, api_key: str, model: str, reasoning_effort: str, client=None):
        self._client = client or groq.AsyncGroq(api_key=api_key, max_retries=0)
        self._model = model
        self._effort = reasoning_effort

    async def stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        try:
            response = await asyncio.wait_for(
                self._client.chat.completions.create(
                    model=self._model, messages=messages, stream=True,
                    reasoning_effort=self._effort, include_reasoning=False,
                ),
                TOKEN_TIMEOUT_S,
            )
            chunks = aiter(response)
            while True:
                try:
                    chunk = await asyncio.wait_for(anext(chunks), TOKEN_TIMEOUT_S)
                except StopAsyncIteration:
                    return
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except TimeoutError:
            raise ProviderError("llm", "Groq timed out") from None
        except groq.RateLimitError as error:
            try:
                retry_after = float(error.response.headers.get("retry-after", ""))
            except ValueError:
                retry_after = 10.0
            raise ProviderError("llm", "rate limited", retry_after) from None
        except groq.APIStatusError as error:
            raise ProviderError("llm", f"Groq request failed (HTTP {error.status_code})") from None
        except groq.APIError as error:
            raise ProviderError("llm", f"Groq request failed ({type(error).__name__})") from None
