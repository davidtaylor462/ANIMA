import pytest

from app.emotion.outputs import cut_in_after, describe, style
from app.emotion.state import Mood, Rating

HURT = Rating(-0.9, 0.4, -0.3, -1.0)
KIND = Rating(0.6, 0.2, 0.0, 1.0)


def run(mood, start, seconds):
    t = start
    for _ in range(int(seconds / 0.5)):
        t += 0.5
        mood.tick(t)
    return t


def pleasure(mood):
    return mood.values[0]


def test_starts_at_baseline():
    mood = Mood()
    run(mood, 0, 5)
    assert mood.values == (0.2, 0.0, 0.0) and mood.affinity == 0.3


def test_a_rating_hits_fast_and_fades_slowly():
    mood = Mood()
    mood.rate(HURT)
    t = run(mood, 0, 2)
    low = pleasure(mood)
    assert low < -0.6
    t = run(mood, t, 20)
    assert low < pleasure(mood) < (low + 0.2) / 2  # not yet half-way back
    run(mood, t, 20)
    assert pleasure(mood) > (low + 0.2) / 2


def test_one_kind_sentence_does_not_undo_a_hurtful_one():
    mood = Mood()
    mood.rate(HURT)
    t = run(mood, 0, 3)
    before = pleasure(mood)
    mood.rate(KIND)
    run(mood, t, 3)
    assert pleasure(mood) - before < 0.15


def test_affinity_moves_slowly_and_stays_in_range():
    mood = Mood()
    mood.rate(KIND)
    assert mood.affinity == pytest.approx(0.35) and mood.moved_by == "words"
    for _ in range(40):
        mood.rate(HURT)
    assert mood.affinity == 0.0


def test_face_and_voice_only_nudge_and_expire():
    mood = Mood()
    t = 0.0
    for _ in range(10):
        mood.face(1.0, 1.0, t)
        mood.voice(1.0, t)
        t += 0.5
        mood.tick(t)
    assert 0.4 < pleasure(mood) <= 0.45 and 0.3 < mood.values[1] <= 0.4
    peak = pleasure(mood)
    run(mood, t, 90)
    assert 0.2 <= pleasure(mood) < (peak + 0.2) / 2


def test_outputs_follow_the_mood():
    mood = Mood()
    assert style(mood) == {"emotion": "neutral", "speed": 1.0}
    assert cut_in_after(mood, 30) == 30
    mood.rate(HURT)
    run(mood, 0, 3)
    assert style(mood)["emotion"] == "sad" and "hurt" in describe(mood)
    happy = Mood()
    happy.rate(Rating(0.8, 1.0, 0, 0))
    run(happy, 0, 3)
    assert style(happy) == {"emotion": "excited", "speed": 1.15}
    assert 15 <= cut_in_after(happy, 30) < 17
    assert "cut in" not in describe(happy)


@pytest.mark.parametrize("hurt, wait, kind", [(-0.6, 10, 0.6), (-0.9, 20, 0.6), (-0.6, 3, 0.9), (-0.4, 3, 0.5)])
def test_no_kind_sentence_snaps_back_across_baseline(hurt, wait, kind):
    mood = Mood()
    mood.rate(Rating(hurt, 0, 0, 0))
    t = run(mood, 0, wait)
    before = pleasure(mood)
    mood.rate(Rating(kind, 0, 0, 0))
    run(mood, t, 3)
    assert pleasure(mood) - before < 0.15


def test_smiling_at_the_camera_does_not_speed_recovery_past_halfway():
    mood = Mood()
    mood.rate(Rating(-0.5, 0, 0, 0))
    t = run(mood, 0, 3)
    low = pleasure(mood)
    for _ in range(40):  # 20 s of smiling
        mood.face(1.0, 0.0, t)
        t += 0.5
        mood.tick(t)
    assert pleasure(mood) < (low + 0.2) / 2


@pytest.mark.parametrize("offset, emotion", [(-0.45, "sad"), (-0.1, "neutral"), (0.12, "neutral"), (0.4, "content")])
def test_thresholds_are_even_around_the_baseline(offset, emotion):
    mood = Mood()
    mood.rate(Rating(offset, 0, 0, 0))
    run(mood, 0, 3)
    assert style(mood)["emotion"] == emotion


def test_ordinary_voice_wobble_is_not_reported_as_the_mover():
    mood = Mood()
    mood.rate(Rating(-0.8, 0, 0, 0))
    t = 0.0
    for i in range(80):
        mood.voice(0.6 if i % 3 else -0.6, t)
        t += 0.5
        mood.tick(t)
    assert mood.moved_by == "words"
    for _ in range(12):
        mood.voice(0.9, t)
        t += 0.5
        mood.tick(t)
    assert mood.moved_by == "voice"
