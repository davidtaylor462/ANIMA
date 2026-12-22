"""Meaning vectors from a small local sentence model (all-MiniLM-L6-v2)."""

from pathlib import Path

import numpy as np
import onnxruntime
from tokenizers import Tokenizer

MAX_TOKENS = 128


class Embedder:
    def __init__(self, directory: str):
        options = onnxruntime.SessionOptions()
        options.inter_op_num_threads = 1
        options.intra_op_num_threads = 1
        self._session = onnxruntime.InferenceSession(
            str(Path(directory) / "model.onnx"), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self._tokenizer = Tokenizer.from_file(str(Path(directory) / "tokenizer.json"))

    def embed(self, text: str) -> np.ndarray:
        """Unit vector. Blocking (a few ms): call from a thread."""
        encoded = self._tokenizer.encode(text)
        ids = encoded.ids[: sum(encoded.attention_mask)]  # drop the padding
        if len(ids) > MAX_TOKENS:
            ids = ids[: MAX_TOKENS - 1] + ids[-1:]
        row = np.array([ids], np.int64)
        hidden = self._session.run(
            None, {"input_ids": row, "attention_mask": np.ones_like(row), "token_type_ids": np.zeros_like(row)}
        )[0][0]
        vector = hidden.mean(axis=0)
        return (vector / np.linalg.norm(vector)).astype(np.float32)
