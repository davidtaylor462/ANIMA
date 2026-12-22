import asyncio
import json

import pytest

from app.emotion.state import Rating
from app.types import ProviderError
from tests.fakes import FakeRater

HURT = Rating(-0.9, 0.4, -0.3, -1.0)


def system(messages):
    return " ".join(m["content"] for m in messages if m["role"] == "system")


async def test_rating_moves_the_next_reply_not_this_one(drive):
    rater = FakeRater(HURT)
    d = drive(rater=rater)
    await d.say("you are useless")
    await d.silence(80)
    assert d.of("mood")[-1]["pleasure"] < -0.4 and d.of("mood")[-1]["moved_by"] == "words"
    assert d.tts.styles[-1]["emotion"] == "neutral" and "hurt" not in system(d.llm.calls[-1])
    await d.say("well")
    assert d.tts.styles[-1]["emotion"] == "sad" and "hurt" in system(d.llm.calls[-1])
    assert rater.calls[1] == ("well", "Sure.")


async def test_a_slow_failing_or_limited_rating_changes_nothing(drive):
    for trouble in ("stall", "error", "limit"):
        rater = FakeRater(HURT)
        if trouble == "stall":
            rater.stall = True
        else:
            rater.error = ProviderError("llm", "no", 7.0 if trouble == "limit" else None)
        d = drive(rater=rater)
        await d.say("hello")
        await d.say("again")
        assert len(d.llm.calls) == 2 and d.playback.audio and not d.of("error")
        assert d.of("mood")[-1]["pleasure"] == 0.2
        assert len(rater.calls) == (1 if trouble == "limit" else 2)


async def test_a_taken_back_turn_is_rated_as_one(drive):
    rater = FakeRater(HURT)
    rater.stall = True
    d = drive(rater=rater, duck_enabled=False)
    d.llm.stall = True
    await d.say("I want")
    d.llm.stall = False
    await d.say("a coffee")
    assert rater.calls[-1][0] == "I want a coffee"
    assert sum(not task.done() for task in d.session._ratings) == 1


async def test_face_moves_the_mood_and_junk_does_not(drive):
    d = drive()
    await d.silence(20)
    for junk in ({"valence": "1", "arousal": 0}, {"valence": float("nan"), "arousal": 0}, {"valence": True, "arousal": 1}, {}):
        await d.session.client_message({"type": "face", **junk})
    await d.silence(20)
    assert d.of("mood")[-1]["pleasure"] == 0.2
    for _ in range(6):
        await d.session.client_message({"type": "face", "valence": 99, "arousal": 0})
        await d.silence(16)
    assert 0.4 < d.of("mood")[-1]["pleasure"] <= 0.45 and d.of("mood")[-1]["moved_by"] == "face"


async def test_cut_in_comes_sooner_when_energised(drive):
    for arousal, expected in ((0.0, False), (1.0, True)):
        d = drive(cut_in_after_s=2.0, rater=FakeRater(Rating(0.3, arousal, 0, 0)))
        await d.say("hi")
        await d.silence(60)
        d.stt.queue("and then and then")
        await d.speak(40)  # about 1.3 s: past half of 2 s, short of all of it
        await d.silence(5)
        assert ("cut_in" in d.decisions()) is expected


async def test_switched_off_means_none_of_it(drive):
    rater = FakeRater(HURT)
    d = drive(rater=rater, emotion_enabled=False)
    await d.say("hello")
    await d.session.client_message({"type": "face", "valence": 1, "arousal": 1})
    await d.silence(40)
    assert not rater.calls and not d.of("mood") and d.tts.styles == [None]
    assert "mood" not in system(d.llm.calls[0])


async def test_the_log_records_the_mood(drive):
    d = drive()
    await d.say("hello")
    await d.session.client_message({"type": "client_timing", "turn_id": 1, "response_ms": 500})
    await d.silence(60)
    record = json.loads(d.log_path.read_text().splitlines()[0])
    assert record["emotion"] is True and record["mood"] == [0.2, 0.0, 0.0, 0.3]


async def test_an_older_slow_rating_does_not_overwrite_a_newer_one(drive):
    release = asyncio.Event()

    class Rater(FakeRater):
        async def rate(self, user_text, last_reply):
            if user_text == "you are lovely":
                await release.wait()
                return Rating(0.9, 0, 0, 1)
            return HURT

    d = drive(rater=Rater())
    await d.say("you are lovely")
    await d.say("I hate you")
    release.set()
    await d.silence(80)
    assert d.of("mood")[-1]["pleasure"] < 0


@pytest.mark.parametrize("status, calls", [(401, 1), (400, 3)])
async def test_a_rating_that_cannot_work_stops_and_says_so(drive, status, calls):
    rater = FakeRater()
    rater.error = ProviderError("llm", f"mood rating failed (HTTP {status})", status=status)
    d = drive(rater=rater)
    for _ in range(5):
        await d.say("hello")
    await d.silence(20)
    assert len(rater.calls) == calls and not d.of("error")
    assert str(status) in d.of("mood")[-1]["note"]
