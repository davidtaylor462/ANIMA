"""Anima's mood: pleasure, arousal and dominance with inertia, plus affinity for the user."""

from dataclasses import dataclass

TICK_S = 0.5
BASELINE = (0.2, 0.0, 0.0)
ATTACK = 0.5  # share of the gap closed per tick when moving away from baseline
RELEASE = 1 - 0.5 ** (TICK_S / 30)  # half-way back to baseline in 30 s
WORDS_HOLD_TICKS = 6  # a rating pulls for 3 s, then the mood drifts home
NUDGE_FRESH_S = 1.5
FACE_PLEASURE, FACE_AROUSAL, VOICE_AROUSAL = 0.25, 0.2, 0.2
AFFINITY_STEP = 0.05
NEAR = 0.1  # this close to baseline, either side counts as home
LABEL_QUIET_TICKS = 20  # words stay "the last mover" for 10 s
SMOOTHING = 0.2
VOICE_CLEAR, FACE_CLEAR = 0.5, 0.3  # smoothed strength that is more than ordinary wobble


SCENES = {
    "rain": "rain at a window", "sunset": "a sunset", "stars": "a starry night",
    "confetti": "confetti", "snow": "snow",
}


@dataclass(frozen=True)
class Moment:
    """A clip worth sending now."""

    scene: str
    caption: str
    asked: bool  # the user asked for it


@dataclass(frozen=True)
class Rating:
    """How a message should move the mood: offsets from baseline, each -1..1."""

    pleasure: float
    arousal: float
    dominance: float
    warmth: float
    moment: Moment | None = None


def clamp(value: float, low: float = -1.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


class Mood:
    def __init__(self):
        self.values: tuple[float, float, float] = BASELINE
        self.affinity = 0.3
        self.moved_by = ""
        self._words = BASELINE
        self._hold = 0
        self._face: tuple[float, float, float] | None = None  # valence, arousal, seen at
        self._voice: tuple[float, float] | None = None  # arousal, heard at
        self._since_words = LABEL_QUIET_TICKS
        self._smooth_face = self._smooth_voice = 0.0

    def rate(self, rating: Rating) -> None:
        offsets = (rating.pleasure, rating.arousal, rating.dominance)
        self._words = tuple(clamp(b + o) for b, o in zip(BASELINE, offsets))
        self._hold = WORDS_HOLD_TICKS
        self.affinity = clamp(self.affinity + AFFINITY_STEP * rating.warmth, 0.0, 1.0)
        self.moved_by = "words"
        self._since_words = 0

    def face(self, valence: float, arousal: float, now: float) -> None:
        self._face = (clamp(valence), clamp(arousal), now)

    def voice(self, arousal: float, now: float) -> None:
        self._voice = (clamp(arousal), now)

    def tick(self, now: float) -> None:
        pleasure, arousal, dominance = self._words if self._hold else BASELINE
        self._hold = max(0, self._hold - 1)
        self._since_words += 1
        face = voice = 0.0
        if self._face and now - self._face[2] <= NUDGE_FRESH_S:
            pleasure += FACE_PLEASURE * self._face[0]
            arousal += FACE_AROUSAL * self._face[1]
            face = max(self._face[:2], key=abs)
        if self._voice and now - self._voice[1] <= NUDGE_FRESH_S:
            arousal += VOICE_AROUSAL * self._voice[0]
            voice = self._voice[0]
        # Smoothed, so that one odd reading is not announced as what moved her.
        self._smooth_face += SMOOTHING * (face - self._smooth_face)
        self._smooth_voice += SMOOTHING * (voice - self._smooth_voice)
        if self._since_words > LABEL_QUIET_TICKS:
            if abs(self._smooth_face) > FACE_CLEAR:
                self.moved_by = "face"
            elif abs(self._smooth_voice) > VOICE_CLEAR:
                self.moved_by = "voice"
        self.values = tuple(
            _step(v, clamp(t), b) for v, t, b in zip(self.values, (pleasure, arousal, dominance), BASELINE)
        )


def _step(value: float, target: float, home: float) -> float:
    """Fast when pushed further from home, slow on the way back."""
    if abs(value - home) >= NEAR and (value - home) * (target - home) < 0:
        target = home  # across home from here: recover first, never leap over
        rate = RELEASE
    else:
        rate = ATTACK if abs(target - home) > abs(value - home) else RELEASE
    return value + rate * (target - value)
