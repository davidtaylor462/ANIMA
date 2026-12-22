import asyncio

from app.transport.playback import PlaybackTrack


async def test_silence_when_empty():
    track = PlaybackTrack()
    f = await track.recv()
    assert f.samples == 960 and f.sample_rate == 48000
    assert not f.to_ndarray().any() and track.samples_played == 0


async def test_counts_only_real_audio_and_flush_drops_rest():
    track = PlaybackTrack()
    first = []
    track.on_first_audio = lambda: first.append(1)
    track.start_reply()
    track.enqueue(b"\x01\x00" * 2000)
    await track.recv()
    await track.recv()
    assert track.samples_played == 1920 and first == [1]
    track.flush()
    assert not (await track.recv()).to_ndarray().any() and track.samples_played == 1920


async def test_drained_waits_until_audio_has_left():
    track = PlaybackTrack()
    track.start_reply()
    track.enqueue(b"\x01\x00" * 960)
    waiter = asyncio.create_task(track.drained())
    await asyncio.sleep(0.01)
    assert not waiter.done()
    await track.recv()
    await asyncio.wait_for(waiter, 1)
