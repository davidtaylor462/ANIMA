import numpy as np

from app.turn.vad import SileroVad


def test_vad_on_silence():
    v = SileroVad("models/silero_vad.onnx")
    assert v.probability(np.zeros(512, np.int16)) < 0.1
