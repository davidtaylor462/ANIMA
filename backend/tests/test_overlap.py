from app.types import Word

WORDS = [Word("one", 0.0, 0.4), Word("two", 0.4, 0.8), Word("three", 0.8, 1.2)]


async def speaking(drive, **kwargs):
    """A reply that is still playing, one second in."""
    d = drive(**kwargs)
    d.tts.words = WORDS
    d.playback.hold = True
    await d.say("hello")
    d.playback.samples_played = 48000
    return d


def stopped(d):
    return d.playback.flushed


async def test_a_sound_lowers_the_volume_first(drive):
    d = await speaking(drive)
    await d.speak(6)
    assert d.playback.gain == 0.2 and not stopped(d)


async def test_listening_word_restores_and_records_nothing(drive):
    d = await speaking(drive)
    d.stt.queue("Mhm.")
    await d.speak(8)
    await d.silence(5)
    assert d.playback.gain == 1.0 and not stopped(d)
    d.playback.hold = False
    await d.silence(40)
    assert d.roles() == ["user", "assistant"] and len(d.llm.calls) == 1
    assert not any("Mhm" in m["text"] for m in d.of("transcript"))


async def test_cough_restores_after_600ms(drive):
    d = await speaking(drive)
    await d.speak(8)
    await d.silence(8)
    assert d.playback.gain == 0.2
    await d.silence(10)
    assert d.playback.gain == 1.0 and not stopped(d) and len(d.llm.calls) == 1


async def test_stop_word_silences_her_without_an_answer(drive):
    d = await speaking(drive)
    await d.speak(6)
    d.stt.queue("Stop.")
    d.hear("Stop.")
    await d.speak(1)
    assert stopped(d) and d.last() == "one two"
    await d.silence(12)
    assert len(d.llm.calls) == 1 and d.roles() == ["user", "assistant"]
    assert d.decisions()[-1] == "stop"


async def test_other_words_stop_her_and_are_answered(drive):
    d = await speaking(drive)
    d.stt.queue("actually no")
    await d.speak(8)
    await d.silence(5)
    assert stopped(d)
    await d.silence(8)
    assert len(d.llm.calls) == 2 and d.llm.calls[-1][-1]["content"] == "actually no"


async def test_a_long_sound_stops_her(drive):
    d = await speaking(drive)
    await d.speak(30)
    assert not stopped(d)
    await d.speak(5)
    assert stopped(d)


async def test_reply_ending_while_ducked_is_harmless(drive):
    d = await speaking(drive)
    await d.speak(8)
    d.playback.hold = False
    await d.silence(30)
    assert d.playback.gain == 1.0 and d.roles() == ["user", "assistant"]
    assert d.of("state")[-1]["value"] == "listening"
    await d.say("next")
    assert len(d.llm.calls) == 2 and d.llm.calls[-1][-1]["content"] == "next"
