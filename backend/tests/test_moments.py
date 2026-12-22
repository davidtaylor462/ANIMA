import asyncio
import json

from app.emotion.rater import parse
from app.emotion.state import Moment, Rating
from app.types import ProviderError
from tests.fakes import FakeRater, settle

MOOD = {"pleasure": 0.1, "arousal": 0, "dominance": 0, "warmth": 0}


def answer(moment):
    return json.dumps(MOOD | {"moment": moment})


def test_parse_reads_a_moment():
    got = parse(answer({"scene": "sunset", "caption": " Here is our sunset " + "x" * 100, "asked": True}))
    assert got.moment.scene == "sunset" and got.moment.asked
    assert got.moment.caption.startswith("Here is our sunset") and len(got.moment.caption) == 80


def test_a_bad_moment_is_dropped_but_the_mood_is_kept():
    for moment in (None, "sunset", {"scene": "volcano", "caption": "x"}, {"scene": "rain", "caption": " "}, {"scene": "rain"}):
        got = parse(answer(moment))
        assert got is not None and got.moment is None and got.pleasure == 0.1


def rating(asked):
    return Rating(0, 0, 0, 0, Moment("rain", "Listen to that", asked))


async def test_an_asked_for_clip_is_always_sent(drive):
    d = drive(rater=FakeRater(rating(True)))
    await d.say("show me the rain")
    await d.say("again please")
    await settle()
    assert [(m["turn_id"], m["scene"], m["caption"]) for m in d.of("moment")] == [
        (1, "rain", "Listen to that"), (2, "rain", "Listen to that")
    ]
    assert "rain at a window" in " ".join(m["content"] for m in d.llm.calls[0])


async def test_an_unasked_clip_waits_for_the_interval(drive):
    d = drive(rater=FakeRater(rating(False)))
    await d.say("hello")
    await d.say("again")
    await settle()
    assert len(d.of("moment")) == 1
    soon = drive(rater=FakeRater(rating(False)), moment_interval_s=0.0)
    await soon.say("hello")
    await soon.say("again")
    await settle()
    assert len(soon.of("moment")) == 2


async def test_switched_off_means_no_clips_and_no_promise(drive):
    for off in ({"moments_enabled": False}, {"emotion_enabled": False}):
        d = drive(rater=FakeRater(rating(True)), **off)
        await d.say("show me the rain")
        await settle()
        assert not d.of("moment")
        assert "animated clip" not in " ".join(m["content"] for m in d.llm.calls[0])
    plain = drive()
    await plain.say("show me the rain")
    assert "animated clip" not in " ".join(m["content"] for m in plain.llm.calls[0])


def test_an_odd_scene_value_does_not_lose_the_mood():
    for scene in (["rain"], {"rain": 1}, 3, None):
        got = parse(answer({"scene": scene, "caption": "x"}))
        assert got is not None and got.moment is None and got.pleasure == 0.1


async def test_words_taken_back_send_no_clip(drive):
    d = drive(rater=FakeRater(rating(True)))
    d.llm.stall = True
    await d.say("show me the sunset")
    await settle()
    assert not d.of("moment")  # not before she is heard: the words may still be taken back
    d.llm.stall = False
    d.hear("show me the sunset no wait the rain")
    await d.speak(12)
    d.hear("show me the sunset no wait the rain")
    await d.silence(40)
    await settle()
    assert [m["turn_id"] for m in d.of("moment")] == [2]


async def test_a_failed_reply_still_sends_the_clip_asked_for(drive):
    d = drive(rater=FakeRater(rating(True)))
    d.llm.fail_once(ProviderError("llm", "no"))
    await d.say("show me the rain")
    await settle()
    assert len(d.of("moment")) == 1


async def test_nothing_is_promised_while_ratings_are_blocked(drive):
    rater = FakeRater(rating(True))
    rater.error = ProviderError("llm", "rate limited", 60.0)
    d = drive(rater=rater)
    await d.say("hello")
    await settle()
    await d.say("show me the rain")
    assert "animated clip" not in " ".join(m["content"] for m in d.llm.calls[-1])


async def test_the_reply_is_not_told_a_clip_is_certain(drive):
    d = drive(rater=FakeRater(rating(True)))
    await d.say("show me the rain")
    note = " ".join(m["content"] for m in d.llm.calls[0])
    assert "you will try" in note and "you are sending it" not in note
