"""Asks a model what is worth remembering from the latest turns."""

import asyncio
import json
import re
from dataclasses import dataclass
from datetime import date, timedelta

import groq

from app.types import ProviderError

TIMEOUT_S = 10.0
# Never stored, whatever the model says: long digit runs (cards, identity numbers) and secrets by name.
SECRET_WORDS = re.compile(
    r"\b(passwords?|passcodes?|passphrase|pin (code|number|is)|pin \d+|cvv|cvc|security code|ssn|social security"
    r"|national insurance|passport (number|no\b)|(card|account|identity|id|licen[cs]e) number|login|wi-?fi key|dni)\b",
    re.IGNORECASE,
)
DIGIT_WORDS = "zero one two three four five six seven eight nine".split()
DIGIT_WORD = re.compile(rf"\b({'|'.join(DIGIT_WORDS)})\b", re.IGNORECASE)
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
LONG_NUMBER = re.compile(r"(\d([\s./\u2010-\u2015-]|, | and then )*){6,}\d")
PROMPT = (
    "You keep the long-term memory of a companion called Anima. From the new turns, list what is worth "
    "remembering about the user: lasting facts and preferences (kind \"fact\"), and events with how the user "
    "feels about them (kind \"event\"). Write each as one short sentence about \"the user\". To change or "
    "contradict a known memory, give its id; otherwise id is null. Do not repeat what is already known. For an "
    "event worth asking about later, set follow_up to the question and due to the date from which to ask "
    "(YYYY-MM-DD). Never record passwords, card numbers or identity numbers. Small talk gives an empty list. "
    "Answer with JSON only: {\"memories\": [{\"id\", \"kind\", \"text\", \"feeling\", \"follow_up\", \"due\"}]}"
)


@dataclass(frozen=True)
class Change:
    id: int | None
    kind: str
    text: str
    feeling: str | None
    follow_up: str | None
    due: str | None


def _text(value) -> str | None:
    return value.strip()[:300] or None if isinstance(value, str) else None


def sensitive(text: str) -> bool:
    if SECRET_WORDS.search(text):
        return True
    digits = DIGIT_WORD.sub(lambda m: str(DIGIT_WORDS.index(m[1].lower())), DATE.sub(" date ", text))
    return bool(LONG_NUMBER.search(digits))


def parse(content: str | None, today: date) -> list[Change]:
    try:
        items = json.loads(content or "")["memories"]
        assert isinstance(items, list)
    except (ValueError, KeyError, TypeError, AssertionError):
        return []
    changes = []
    for item in items:
        if not isinstance(item, dict) or not _text(item.get("text")):
            continue
        text, feeling, follow_up = (_text(item.get(k)) for k in ("text", "feeling", "follow_up"))
        if sensitive(" ".join(filter(None, (text, feeling, follow_up)))):
            continue
        due = None
        if follow_up:
            try:
                due = date.fromisoformat(item.get("due")).isoformat()
            except (ValueError, TypeError):
                due = (today + timedelta(days=1)).isoformat()
        memory_id = item.get("id")
        kind = item.get("kind") if item.get("kind") in ("fact", "event") else "fact"
        changes.append(Change(memory_id if type(memory_id) is int else None, kind, text, feeling, follow_up, due))
    return changes


class GroqExtractor:
    def __init__(self, api_key: str, model: str, client=None):
        self._client = client or groq.AsyncGroq(api_key=api_key, max_retries=0)
        self._model = model

    async def extract(self, turns, existing, today: date) -> list[Change]:
        """turns: (what Anima had said, what the user said). existing: memories that may need updating."""
        known = "\n".join(f"id {m.id} ({m.kind}): {m.text}" for m in existing) or "(none)"
        talk = "\n".join(f"Anima: {said}\nUser: {user}" if said else f"User: {user}" for said, user in turns)
        content = f"Today is {today.isoformat()} ({today:%A}).\nKnown memories:\n{known}\nNew turns:\n{talk}"
        try:
            response = await asyncio.wait_for(
                self._client.chat.completions.create(
                    model=self._model,
                    messages=[{"role": "system", "content": PROMPT}, {"role": "user", "content": content}],
                    response_format={"type": "json_object"}, reasoning_effort="low", include_reasoning=False,
                ),
                TIMEOUT_S,
            )
        except TimeoutError:
            raise ProviderError("llm", "saving memories timed out") from None
        except groq.RateLimitError as error:
            try:
                retry_after = float(error.response.headers.get("retry-after", ""))
            except ValueError:
                retry_after = 60.0
            raise ProviderError("llm", "saving memories was rate limited", retry_after) from None
        except groq.APIStatusError as error:
            status = error.status_code
            raise ProviderError("llm", f"saving memories failed (HTTP {status})", status=status) from None
        except groq.APIError as error:
            raise ProviderError("llm", f"saving memories failed ({type(error).__name__})") from None
        return parse(response.choices[0].message.content, today)
