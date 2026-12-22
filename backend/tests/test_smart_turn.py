import numpy as np
import pytest

from app.config import BACKEND_DIR
from app.turn.smart_turn import SAMPLES, SmartTurn, prepare
from app.turn.whisper_features import compute_whisper_log_mel_features

MODEL = BACKEND_DIR / "models" / "smart-turn-v3.2-cpu.onnx"


def test_short_audio_is_padded_at_the_start():
    out = prepare(np.full(16000, 16384, np.int16))
    assert out.shape == (SAMPLES,) and out.dtype == np.float32
    assert not out[:-16000].any() and np.allclose(out[-16000:], 0.5)


def test_long_audio_keeps_the_last_eight_seconds():
    pcm = np.zeros(SAMPLES + 16000, np.int16)
    pcm[-1] = 16384
    out = prepare(pcm)
    assert len(out) == SAMPLES and out[-1] == 0.5


def test_features_have_the_model_shape():
    assert compute_whisper_log_mel_features(prepare(np.zeros(16000, np.int16))).shape == (80, 800)


@pytest.mark.skipif(not MODEL.exists(), reason="run scripts/fetch_smart_turn.sh")
def test_model_scores_audio():
    noise = (np.random.default_rng(0).standard_normal(32000) * 3000).astype(np.int16)
    assert 0.0 <= SmartTurn(str(MODEL)).score(noise) <= 1.0
