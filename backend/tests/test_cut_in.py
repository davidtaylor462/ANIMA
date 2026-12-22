from app.types import Word


async def monologue(drive, **kwargs):
    d = drive(cut_in_after_s=1.0, **kwargs)
    d.tts.words = [Word("mm", 0.0, 0.4)]
    d.playback.hold = True
    d.stt.queue("and then and then")
    await d.speak(40)
    await d.silence(5)
    return d


async def test_long_talk_is_cut_into_at_a_short_pause(drive):
    d = await monologue(drive)
    assert d.playback.audio and d.decisions() == ["cut_in"]
    messages = d.llm.calls[-1]
    assert "cut in" in messages[-2]["content"] and messages[-1]["content"] == "and then and then"


async def test_carrying_on_neither_ducks_nor_stops_her_and_is_answered_after(drive):
    d = await monologue(drive)
    d.stt.queue("anyway the point is")
    await d.speak(40)
    await d.silence(12)
    assert d.playback.gain == 1.0 and not d.playback.flushed and len(d.llm.calls) == 1
    d.playback.hold = False
    await d.silence(5)
    assert len(d.llm.calls) == 2 and d.llm.calls[-1][-1]["content"] == "anyway the point is"
    assert d.decisions() == ["cut_in", "after_cut_in"]
    assert d.roles() == ["user", "assistant", "user", "assistant"]
    assert d.of("timings")[-1]["false_turn_ends"] == 0


async def test_stop_word_still_stops_a_cut_in(drive):
    d = await monologue(drive)
    await d.speak(8)
    d.hear("wait")
    await d.speak(1)
    assert d.playback.flushed


async def test_cut_in_can_be_switched_off(drive):
    d = await monologue(drive, cut_in_enabled=False)
    assert d.decisions() == [] and not d.playback.audio
    await d.silence(5)
    assert d.decisions() == ["silence"]
    assert not any("cut in" in m["content"] for m in d.llm.calls[-1])


async def test_stop_in_passing_does_not_stop_a_cut_in(drive):
    d = await monologue(drive)
    await d.speak(8)
    d.hear("I couldn't stop laughing")
    await d.speak(1)
    assert not d.playback.flushed
