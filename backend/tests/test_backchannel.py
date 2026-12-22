from app.pipeline.backchannel import make_clips
from app.types import ProviderError
from tests.fakes import FakeScorer, FakeTts, settle


async def thinking_aloud(d, frames):
    d.stt.queue("so")
    await d.speak(frames)
    await d.silence(5)
    await d.silence(2)


async def test_make_clips():
    assert await make_clips(FakeTts()) == [b"\x01\x00" * 960]  # unscaled


async def test_sound_at_an_unfinished_pause_after_four_seconds(drive):
    d = drive(scorer=FakeScorer(0.1), backchannel_enabled=True)
    await settle()
    await thinking_aloud(d, 60)          # about 2 s
    assert d.playback.clips == []
    await thinking_aloud(d, 80)          # past 4 s
    assert len(d.playback.clips) == 1 and d.decisions() == ["listening_sound"]
    await thinking_aloud(d, 80)          # 2.8 s later: too soon
    assert len(d.playback.clips) == 1
    await thinking_aloud(d, 120)
    assert len(d.playback.clips) == 2
    assert d.roles() == [] and not d.playback.audio


async def test_no_sound_at_a_finished_pause(drive):
    d = drive(scorer=FakeScorer(0.9), backchannel_enabled=True)
    await settle()
    await thinking_aloud(d, 140)
    assert d.playback.clips == []


async def test_failed_synthesis_leaves_the_session_working(drive):
    d = drive(scorer=FakeScorer(0.1), backchannel_enabled=True)

    async def broken():
        raise ProviderError("tts", "no")

    real, d.tts.open = d.tts.open, broken
    await settle()
    d.tts.open = real
    await thinking_aloud(d, 140)
    assert d.playback.clips == []
    await d.silence(30)
    assert d.playback.audio


async def test_the_sound_is_quiet(drive):
    d = drive(scorer=FakeScorer(0.1), backchannel_enabled=True)
    await settle()
    await thinking_aloud(d, 140)
    assert d.playback.clips == [bytes(1920)]  # amplitude 1 at half gain
