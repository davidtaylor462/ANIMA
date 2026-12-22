import numpy as np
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


async def test_gain_scales_the_reply_and_resets_with_the_next_one():
    track = PlaybackTrack()
    track.start_reply()
    track.enqueue(np.full(960, 1000, np.int16).tobytes())
    track.gain = 0.2
    assert (await track.recv()).to_ndarray().max() == 200
    track.start_reply()
    assert track.gain == 1.0


async def test_clip_is_heard_but_not_counted():
    track = PlaybackTrack()
    heard = []
    track.on_first_audio = lambda: heard.append(True)
    track.start_reply()
    track.play_clip(np.full(1920, 500, np.int16).tobytes())
    assert (await track.recv()).to_ndarray().max() == 500
    assert track.samples_played == 0 and not heard
    track.flush()
    assert not (await track.recv()).to_ndarray().any()
