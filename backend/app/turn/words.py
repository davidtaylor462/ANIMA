"""Tells a stop word from a listening sound from real speech."""

import re


# Words that may come before a command without making it part of a sentence.
LEAD_INS = {"no", "please", "hey", "anima"}


def _tokens(text: str) -> list[str]:
    cleaned = re.sub(r"[^a-z' ]", "", text.lower().replace("-", " "))
    cleaned = re.sub(r"\b(m+|u+h+) (h+m+|h+u+h+)\b", r"\1\2", cleaned)  # "mm hmm", "uh huh"
    return [re.sub(r"(.)\1+", r"\1", word) for word in cleaned.split()]  # "mhmm"


def _phrases(phrases: list[str]) -> list[list[str]]:
    return [_tokens(p) for p in phrases]


def classify(text: str, stop: list[str], listening: list[str]) -> str:
    """"stop", "listening", "other" or "none"."""
    words = _tokens(text)
    if not words:
        return "none"
    padded = f" {' '.join(words)} "
    if any(f" {' '.join(p)} " in padded for p in _phrases(stop)):
        return "stop"
    allowed = {w for p in _phrases(listening) for w in p}
    return "listening" if all(w in allowed for w in words) else "other"


def only_stop(text: str, stop: list[str]) -> bool:
    """True when the utterance is nothing but stop words, so it wants no answer."""
    words = _tokens(text)
    phrases = _phrases(stop)
    i = 0
    while i < len(words):
        match = next((p for p in phrases if words[i:i + len(p)] == p), None)
        if not match:
            return False
        i += len(match)
    return bool(words)


def commands_stop(text: str, stop: list[str], listening: list[str]) -> bool:
    """A stop word said to her, not one that turns up in the middle of a sentence."""
    skip = LEAD_INS | {w for p in _phrases(listening) for w in p}
    words = _tokens(text)
    while words and words[0] in skip:
        words = words[1:]
    return any(words[:len(p)] == p for p in _phrases(stop))
