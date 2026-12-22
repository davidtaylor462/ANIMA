"""Smart Turn v3: from the audio alone, does this utterance sound finished?"""

import numpy as np
import onnxruntime

from app.turn.whisper_features import compute_whisper_log_mel_features

SAMPLES = 8 * 16000


def prepare(pcm: np.ndarray) -> np.ndarray:
    """The last 8 s as floats, silence in front when shorter (as the model was trained)."""
    audio = pcm[-SAMPLES:].astype(np.float32) / 32768.0
    return np.pad(audio, (SAMPLES - len(audio), 0))


class SmartTurn:
    def __init__(self, model_path: str):
        options = onnxruntime.SessionOptions()
        options.execution_mode = onnxruntime.ExecutionMode.ORT_SEQUENTIAL
        options.inter_op_num_threads = 1
        options.intra_op_num_threads = 1
        self._session = onnxruntime.InferenceSession(
            model_path, sess_options=options, providers=["CPUExecutionProvider"]
        )

    def score(self, pcm: np.ndarray) -> float:
        """Probability that the turn is finished. Blocking: call from a thread."""
        features = compute_whisper_log_mel_features(prepare(pcm))
        output = self._session.run(None, {"input_features": features[None]})
        return float(np.asarray(output[0]).reshape(-1)[0])
