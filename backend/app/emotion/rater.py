"""Asks a second model how a message should move Anima's mood."""

import asyncio
import json
import math

import groq

from app.emotion.state import SCENES, Moment, Rating, clamp
from app.types import ProviderError

TIMEOUT_S = 5.0
KEYS = ("pleasure", "arousal", "dominance", "warmth")
PROMPT = (
    "You keep the mood of Anima, a warm spoken companion. Given what the user just said, say how it should "
    "move Anima's mood. It is her mood, not a copy of theirs: when they are sad she is concerned, when they "
    "insult her she is hurt, never hostile. Answer with JSON only, with the keys pleasure, arousal, dominance "
    "and warmth, each a number from -1 to 1. 0 means no change; most small talk is near 0. warmth is how much "
    "this message brings them closer. Add the key moment: null, unless the user asks to see one of these "
    "scenes or one would truly suit what they just said: "
    + ", ".join(f"{key} ({what})" for key, what in SCENES.items())
    + ". Then it is {\"scene\": the key, \"caption\": a short line from Anima, under 80 characters, "
    "\"asked\": true only if the user asked to be shown it}. Most turns are null."
)


class GroqRater:
    def __init__(self, api_key: str, model: str, client=None):
        self._client = client or groq.AsyncGroq(api_key=api_key, max_retries=0)
        self._model = model

    async def rate(self, user_text: str, last_reply: str) -> Rating | None:
        """None when the answer cannot be read."""
        said = f"Anima had said: {last_reply or '(nothing yet)'}\nThe user says: {user_text}"
        try:
            response = await asyncio.wait_for(
                self._client.chat.completions.create(
                    model=self._model,
                    messages=[{"role": "system", "content": PROMPT}, {"role": "user", "content": said}],
                    response_format={"type": "json_object"}, reasoning_effort="low", include_reasoning=False,
                ),
                TIMEOUT_S,
            )
        except TimeoutError:
            raise ProviderError("llm", "mood rating timed out") from None
        except groq.RateLimitError as error:
            try:
                retry_after = float(error.response.headers.get("retry-after", ""))
            except ValueError:
                retry_after = 60.0
            raise ProviderError("llm", "mood rating rate limited", retry_after) from None
        except groq.APIStatusError as error:
            status = error.status_code
            raise ProviderError("llm", f"mood rating failed (HTTP {status})", status=status) from None
        except groq.APIError as error:
            raise ProviderError("llm", f"mood rating failed ({type(error).__name__})") from None
        return parse(response.choices[0].message.content)


def parse(content: str | None) -> Rating | None:
    try:
        data = json.loads(content or "")
        values = [data[key] for key in KEYS]
    except (ValueError, KeyError, TypeError):
        return None
    if not all(type(v) in (int, float) and math.isfinite(v) for v in values):
        return None
    return Rating(*(clamp(float(v)) for v in values), moment=_moment(data.get("moment")))


def _moment(data) -> Moment | None:
    if not isinstance(data, dict) or not isinstance(data.get("scene"), str) or data["scene"] not in SCENES:
        return None
    if not isinstance(data.get("caption"), str):
        return None
    caption = " ".join(data["caption"].split())[:80]
    return Moment(data["scene"], caption, data.get("asked") is True) if caption else None
