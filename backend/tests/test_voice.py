import numpy as np

from app.emotion.voice import VoiceMeter, pitch_hz


def tone(hz, amplitude):
    return (amplitude * np.sin(2 * np.pi * hz * np.arange(512) / 16000)).astype(np.int16)


def meter(*spans):
    m = VoiceMeter()
    for hz, amplitude, count in spans:
        for _ in range(count):
            m.feed(tone(hz, amplitude))
    return m


def test_pitch_of_a_tone():
    assert abs(pitch_hz(tone(200, 8000)) - 200) < 5
    assert pitch_hz(np.zeros(512, np.int16)) is None


def test_needs_a_baseline_first():
    assert meter((150, 3000, 60)).arousal() is None


def test_compares_with_your_own_voice():
    assert abs(meter((150, 3000, 200)).arousal()) < 0.05
    assert meter((150, 3000, 200), (150, 12000, 30)).arousal() > 0.3
    assert meter((150, 3000, 200), (220, 3000, 30)).arousal() > 0.3
    assert meter((150, 3000, 200), (150, 700, 30)).arousal() < -0.3
