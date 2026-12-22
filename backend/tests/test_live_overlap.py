"""Things said over her, with audio and recogniser replies arriving as they really do."""

from app.types import Word

WORDS = [Word("one", 0.0, 0.4), Word("two", 0.4, 0.8), Word("three", 0.8, 1.2)]


async def speaking(drive):
    d = drive()
    d.tts.words = WORDS
    d.playback.hold = True
    await d.say("hello")
    d.playback.samples_played = 48000
    return d


async def over(d, text, frames, delay=0, after=60):
    d.stt.delay = delay
    d.stt.queue(text)
    await d.live(0.9, frames)
    await d.live(0.0, after)


async def test_short_stop_with_a_slow_reply(drive):
    d = await speaking(drive)
    await over(d, "Stop.", 11, delay=9)
    assert d.playback.flushed and len(d.llm.calls) == 1


async def test_hold_on_that_takes_nearly_a_second(drive):
    d = await speaking(drive)
    await over(d, "Hold on.", 28)
    assert d.playback.flushed and len(d.llm.calls) == 1


async def test_short_interruption_is_answered(drive):
    d = await speaking(drive)
    await over(d, "No, actually.", 20, delay=3)
    assert d.playback.flushed and d.llm.calls[-1][-1]["content"] == "No, actually."


async def test_remark_as_the_reply_ends_is_not_lost(drive):
    d = await speaking(drive)
    d.stt.delay = 6
    d.stt.queue("what about tomorrow")
    await d.live(0.9, 12)
    d.playback.hold = False
    await d.live(0.0, 60)
    assert len(d.llm.calls) == 2 and d.llm.calls[-1][-1]["content"] == "what about tomorrow"


async def test_an_early_okay_does_not_hide_the_stop_that_follows(drive):
    d = await speaking(drive)
    d.stt.delay = 6
    d.stt.queue("okay stop")
    await d.live(0.9, 9)
    d.hear("okay")
    await d.live(0.0, 60)
    assert d.playback.flushed


async def test_late_listening_word_still_restores(drive):
    d = await speaking(drive)
    await over(d, "Mhmm.", 10, delay=9)
    assert d.playback.gain == 1.0 and not d.playback.flushed and len(d.llm.calls) == 1


async def test_cough_with_no_reply_at_all_restores(drive):
    d = await speaking(drive)
    d.stt.stall = True
    await d.live(0.9, 8)
    await d.live(0.0, 17)
    assert d.playback.gain == 0.2
    await d.live(0.0, 5)
    assert d.playback.gain == 1.0 and not d.playback.flushed
