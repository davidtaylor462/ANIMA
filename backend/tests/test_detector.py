from app.turn.detector import Event as E
from app.turn.detector import TurnDetector


def run(d, *spans):  # spans: (probability, frames)
    return [e for p, n in spans for _ in range(n) for e in d.feed(p)]


def det():
    return TurnDetector(150, 300, 180)


def test_full_turn():
    assert run(det(), (0.9, 10), (0.0, 10)) == [E.SPEECH_START, E.SUSTAINED, E.DRAFT_SILENCE, E.END_OF_TURN]


def test_pause_then_resume():
    assert run(det(), (0.9, 10), (0.0, 6), (0.9, 3)) == [E.SPEECH_START, E.SUSTAINED, E.DRAFT_SILENCE, E.SPEECH_RESUMED]


def test_short_blip_is_noise():
    assert run(det(), (0.9, 2), (0.0, 10)) == [E.NOISE]


def test_sustained_needs_six_frames():
    assert E.SUSTAINED not in run(det(), (0.9, 5))
    assert E.SUSTAINED in run(det(), (0.9, 6))


def test_quiet_speech_continues_but_does_not_start():
    assert run(det(), (0.4, 10)) == []
    assert run(det(), (0.9, 1), (0.4, 2)) == [E.SPEECH_START]


def test_detector_is_ready_for_the_next_turn():
    d = det()
    run(d, (0.9, 10), (0.0, 10))
    assert run(d, (0.9, 3)) == [E.SPEECH_START]


def test_end_silence_can_be_changed_for_one_pause():
    d = TurnDetector(150, 300, 180)

    def frames(p, n):
        return [e for _ in range(n) for e in d.feed(p)]

    frames(0.9, 10)
    d.set_end_silence(1000)
    assert E.END_OF_TURN not in frames(0.0, 31)
    assert frames(0.0, 1) == [E.END_OF_TURN]
    frames(0.9, 10)
    frames(0.0, 1)
    d.set_end_silence(200)
    assert E.END_OF_TURN in frames(0.0, 6)
    frames(0.9, 10)
    d.set_end_silence(1000)
    frames(0.9, 1)  # speaking again drops the override
    assert E.END_OF_TURN in frames(0.0, 10)
