import pytest

from app.config import load_settings

KEYS = ("DEEPGRAM_API_KEY", "GROQ_API_KEY", "CARTESIA_API_KEY")


def test_missing_keys_are_named(monkeypatch):
    for k in KEYS:
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(SystemExit) as e:
        load_settings(env_file=None)
    assert all(k in str(e.value) for k in KEYS)


def test_defaults(monkeypatch):
    for k in KEYS:
        monkeypatch.setenv(k, "x")
    s = load_settings(env_file=None)
    assert (s.draft_silence_ms, s.end_silence_ms, s.barge_in_ms) == (150, 300, 180)
    assert s.llm_model == "openai/gpt-oss-20b"
