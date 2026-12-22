"""How energised the user sounds, compared with their own usual loudness and pitch."""

from collections import deque

import numpy as np

SAMPLE_RATE = 16000
MIN_HZ, MAX_HZ = 70, 400
BASELINE_FRAMES = 90  # about 3 s of speech before comparisons mean anything
RECENT_FRAMES = 30


def pitch_hz(frame: np.ndarray) -> float | None:
    x = frame.astype(np.float32)
    x -= x.mean()
    n = len(x)
    spectrum = np.fft.rfft(x, 2 * n)
    r = np.fft.irfft(np.abs(spectrum) ** 2)[:n]
    if r[0] <= n * 100**2:  # too quiet to have a pitch
        return None
    low, high = SAMPLE_RATE // MAX_HZ, SAMPLE_RATE // MIN_HZ
    lags = np.arange(low, high + 1)
    score = r[lags] / r[0] * n / (n - lags)
    best = score.max()
    if best < 0.3:
        return None
    # The first peak nearly as high as the best: later ones are lower octaves.
    for i in range(1, len(score) - 1):
        if score[i] >= 0.9 * best and score[i - 1] <= score[i] >= score[i + 1]:
            return SAMPLE_RATE / lags[i]
    return SAMPLE_RATE / lags[int(score.argmax())]


class _Average:
    def __init__(self):
        self.total, self.count, self.recent = 0.0, 0, deque(maxlen=RECENT_FRAMES)

    def add(self, value: float) -> None:
        self.total += value
        self.count += 1
        self.recent.append(value)

    def change(self) -> float:
        return sum(self.recent) / len(self.recent) - self.total / self.count if self.count else 0.0


class VoiceMeter:
    def __init__(self):
        self._loudness = _Average()  # dB
        self._pitch = _Average()  # semitones

    def feed(self, frame: np.ndarray) -> None:
        """One frame of the user's speech."""
        rms = float(np.sqrt(np.mean(frame.astype(np.float32) ** 2)))
        self._loudness.add(20 * np.log10(rms + 1.0))
        hz = pitch_hz(frame)
        if hz:
            self._pitch.add(12 * np.log2(hz / 100))

    def arousal(self) -> float | None:
        if self._loudness.count < BASELINE_FRAMES:
            return None
        return float(np.clip(self._loudness.change() / 12 + self._pitch.change() / 6, -1.0, 1.0))
