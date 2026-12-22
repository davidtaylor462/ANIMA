import json
import wave

import pytest

from app.turn.vad import SileroVad
from app.types import AudioChunk, ProviderError, Word
from tests.fakes import Driver, settle

WORDS = [Word("one", 0.0, 0.4), Word("two", 0.4, 0.8), Word("three", 0.8, 1.2)]


@pytest.fixture
async def make(tmp_path):
    drivers = []

    def build(**kwargs):
        drivers.append(Driver(tmp_path, **kwargs))
        return drivers[-1]

    yield build
    for driver in drivers:
        await driver.close()


async def speaking(d, text="hello"):
    """A reply that is still playing, one second in. For tests that switch ducking off."""
    d.tts.words = WORDS
    d.playback.hold = True
    await d.say(text)
    d.playback.samples_played = 48000


async def test_turn_reuses_draft(make):
    d = make()
    await d.say("hello")
    assert len(d.llm.calls) == 1 and d.playback.audio and d.roles() == ["user", "assistant"]
    assert [m["value"] for m in d.of("state")] == ["thinking", "speaking", "listening"]


async def test_audio_is_held_until_end_of_turn(make):
    d = make()
    d.stt.queue("hello")
    await d.speak(10)
    await d.silence(6)
    assert d.llm.calls and d.playback.audio == b""


async def test_resume_discards_draft(make):
    d = make()
    d.stt.queue("hello")
    d.stt.queue("again")
    await d.speak(10)
    await d.silence(6)
    await d.speak(10)
    await d.silence(10)
    assert d.tts.streams[0].cancelled and len(d.llm.calls) == 2
    assert d.llm.calls[-1][-1]["content"] == "hello again"


async def test_barge_in_keeps_only_heard_words(make):
    d = make(duck_enabled=False)
    await speaking(d)
    await d.speak(6)
    assert d.playback.flushed and d.last() == "one two"
    assert d.of("transcript")[-1]["interrupted"] is True and d.of("transcript")[-1]["text"] == "one two"


async def test_short_sound_does_not_interrupt(make):
    d = make()
    await speaking(d)
    await d.speak(4)
    await d.silence(10)
    assert not d.playback.flushed and len(d.llm.calls) == 1


async def test_resume_before_audio_merges(make):
    d = make()
    d.llm.stall = True
    await d.say("I want")
    d.llm.stall = False
    d.stt.queue("a coffee")
    await d.speak(10)
    await d.silence(10)
    assert d.llm.calls[-1][-1]["content"] == "I want a coffee" and d.roles().count("user") == 1
    assert d.of("timings")[-1]["false_turn_ends"] == 1
    # the screen is told to drop the half sentence of the turn that was taken back
    assert {("user", ""), ("assistant", "")} <= {(m["role"], m["text"]) for m in d.of("transcript") if m["turn_id"] == 1}


async def test_noise_without_words(make):
    d = make()
    d.stt.queue("")
    await d.speak(10)
    await d.silence(10)
    assert d.llm.calls == [] and d.roles() == [] and d.of("state")[-1]["value"] == "listening"


async def test_late_tts_audio_after_barge_in_is_not_played(make):
    d = make(duck_enabled=False)
    d.tts.finish = False
    await speaking(d)
    await d.speak(6)
    d.tts.streams[0].emit(AudioChunk(b"\x02\x00"))
    await settle()
    assert d.playback.audio_after_flush == b"" and d.tts.streams[0].cancelled


async def test_llm_error_keeps_session_alive(make):
    d = make()
    d.llm.fail_once(ProviderError("llm", "rate limited", 0))
    await d.say("hi")
    assert {"type": "error", "stage": "llm", "message": "rate limited"} in d.sent
    assert d.roles() == []
    await d.say("again")
    assert d.playback.audio and d.roles() == ["user", "assistant"]


async def test_long_rate_limit_drops_the_turn_with_a_message(make):
    d = make()
    d.llm.fail_once(ProviderError("llm", "rate limited", 600))
    await d.say("hi")
    await d.say("again")
    assert "retry in" in d.of("error")[-1]["message"] and len(d.llm.calls) == 1


async def test_drafts_off(make):
    d = make(draft_enabled=False)
    d.stt.queue("hello")
    await d.speak(10)
    await d.silence(6)
    assert d.llm.calls == []
    await d.silence(4)
    assert len(d.llm.calls) == 1 and d.playback.audio


async def test_turn_is_logged_with_the_browser_timing(make):
    d = make()
    await d.say("hello")
    await d.session.client_message({"type": "client_timing", "turn_id": 1, "response_ms": 640})
    await d.silence(55)  # past the window in which this turn could still prove a false end
    record = json.loads(d.log_path.read_text().splitlines()[0])
    assert record["response_ms"] == 640 and record["draft_used"] is True
    assert record["interrupted"] is False and record["false_end"] is False
    assert "turn_confirmed" in record["stages"] and "audio_first_sent" in record["stages"]


async def test_malformed_client_message_is_ignored(make):
    d = make()
    await d.session.client_message({"type": "client_timing"})
    await d.session.client_message(["nonsense"])


async def test_recorded_speech_makes_one_turn(make):
    d = make(vad=SileroVad("models/silero_vad.onnx"))
    d.stt.queue("hello there")
    with wave.open("tests/fixtures/hello.wav") as file:
        pcm = file.readframes(file.getnframes())
    await d.session.feed_audio(pcm + bytes(32000))  # 1 s of trailing silence
    await settle()
    assert d.roles() == ["user", "assistant"]


async def test_false_end_after_a_finished_reply_is_still_logged(make):
    d = make()
    await d.say("I want")
    await d.session.client_message({"type": "client_timing", "turn_id": 1, "response_ms": 640})
    d.stt.queue("tea")
    await d.speak(10)
    await d.silence(10)
    assert json.loads(d.log_path.read_text().splitlines()[0])["false_end"] is True


async def test_audio_already_queued_is_not_played_after_barge_in(make):
    d = make(duck_enabled=False)
    d.llm.tokens, d.llm.hang_after_tokens = ["Well hello there, "], True  # model still streaming
    await d.say("hello")
    d.tts.streams[0].emit(AudioChunk(b"\x01\x00"))  # the reply becomes audible
    await settle()
    d.tts.streams[0].emit(AudioChunk(b"\x02\x00"))  # arrives just as you start talking
    await d.speak(6)
    assert d.playback.flushed and d.playback.audio_after_flush == b""


async def test_taking_back_an_unfinished_turn_keeps_earlier_history(make):
    d = make()
    await speaking(d, "hello")
    d.playback.samples_played = 0  # interrupted before anything was heard
    d.stt.queue("")
    await d.speak(6)
    d.stt.stall = True
    await d.silence(10)  # confirmed, still waiting for the transcript
    await d.speak(6)
    assert d.roles() == ["user"] and d.last() == "hello"


async def test_unexpected_failure_does_not_leave_the_session_stuck(make):
    d = make()
    d.llm.fail_once(ValueError("boom"))
    await d.say("hi")
    assert d.of("state")[-1]["value"] == "listening" and d.of("error")
