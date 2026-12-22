import json

from tests.fakes import FakeScorer, settle


async def pause(d, text="hello", frames=10):
    """Speak, then go silent for 5 frames so the pause gets scored."""
    d.stt.queue(text)
    await d.speak(frames)
    await d.silence(5)


def confirmed(d):
    return "thinking" in [m["value"] for m in d.of("state")]


async def test_finished_sounding_turn_is_confirmed_early(drive):
    d = drive(scorer=FakeScorer(0.9))
    await pause(d)
    await d.silence(1)
    assert not confirmed(d)
    await d.silence(1)
    assert confirmed(d)
    decision = d.of("turn_decision")[-1]
    assert decision["decision"] == "finished" and decision["score"] == 0.9 and decision["silence_ms"] == 224


async def test_unfinished_sounding_turn_waits(drive):
    d = drive(scorer=FakeScorer(0.1))
    await pause(d)
    await d.silence(26)
    assert not confirmed(d)
    await d.silence(1)
    assert confirmed(d) and d.decisions() == ["unfinished"]


async def test_scoring_covers_the_utterance(drive):
    scorer = FakeScorer()
    d = drive(scorer=scorer)
    await pause(d, frames=50)
    assert 50 * 512 <= scorer.audio[0] <= 70 * 512
    await d.speak(300)
    await d.silence(5)
    await settle()
    assert scorer.audio[-1] == 8 * 16000


async def test_failing_or_slow_scorer_falls_back(drive):
    for scorer in (FakeScorer(), FakeScorer()):
        if not drive.__dict__.get("second"):
            drive.__dict__["second"] = True
            scorer.error = RuntimeError("broken")
        else:
            scorer.delay = 0.2
        d = drive(scorer=scorer, smart_turn_timeout_ms=10)
        await pause(d)
        await d.silence(4)
        assert not confirmed(d)
        await d.silence(1)
        assert confirmed(d) and d.decisions() == ["silence"]


async def test_resuming_discards_the_score(drive):
    scorer = FakeScorer(0.9)
    d = drive(scorer=scorer)
    await pause(d)
    scorer.error = RuntimeError("broken")  # the next pause gets no score
    await d.speak(5)
    await d.silence(5)
    await d.silence(4)
    assert not confirmed(d)


async def test_smart_turn_can_be_switched_off(drive):
    scorer = FakeScorer(0.9)
    d = drive(scorer=scorer, smart_turn_enabled=False)
    await pause(d)
    await d.silence(5)
    assert confirmed(d) and not scorer.audio


async def test_false_end_counts_from_the_end_of_speech(drive):
    d = drive(duck_enabled=False)
    await d.say("one")          # 10 silent frames: 0.32 s since speech
    await d.silence(25)         # 1.12 s since speech
    await d.say("two")          # resumes within 1.3 s
    assert d.of("timings")[-1]["false_turn_ends"] == 1
    await d.silence(40)         # 1.6 s since speech
    await d.say("three")
    assert d.of("timings")[-1]["false_turn_ends"] == 1


async def test_the_log_records_how_the_turn_was_decided(drive):
    d = drive(scorer=FakeScorer(0.9))
    await pause(d)
    await d.silence(2)
    await d.session.client_message({"type": "client_timing", "turn_id": 1, "response_ms": 500})
    await d.silence(60)
    record = json.loads(d.log_path.read_text().splitlines()[0])
    assert (record["smart_turn"], record["decision"], record["score"]) == (True, "finished", 0.9)
