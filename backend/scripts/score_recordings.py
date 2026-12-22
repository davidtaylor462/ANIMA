"""How often is Smart Turn right on your own recordings?

    uv run python scripts/score_recordings.py recordings/

The folder holds finished/*.wav and unfinished/*.wav (16 kHz mono 16-bit).
"""

import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import BACKEND_DIR  # noqa: E402
from app.turn.smart_turn import SmartTurn  # noqa: E402

THRESHOLD = 0.5


def read(path: Path) -> np.ndarray:
    with wave.open(str(path)) as file:
        if (file.getframerate(), file.getnchannels(), file.getsampwidth()) != (16000, 1, 2):
            raise SystemExit(f"{path}: need 16 kHz mono 16-bit")
        return np.frombuffer(file.readframes(file.getnframes()), np.int16)


def main(folder: Path) -> None:
    model = SmartTurn(str(BACKEND_DIR / "models" / "smart-turn-v3.2-cpu.onnx"))
    right = total = 0
    for label in ("finished", "unfinished"):
        paths = sorted((folder / label).glob("*.wav"))
        hits = 0
        for path in paths:
            score = model.score(read(path))
            ok = (score > THRESHOLD) == (label == "finished")
            hits += ok
            print(f"{'ok ' if ok else 'NO '} {score:.2f}  {label}/{path.name}")
        print(f"{label}: {hits}/{len(paths)}")
        right, total = right + hits, total + len(paths)
    if not total:
        raise SystemExit("no recordings found")
    print(f"overall: {right}/{total} ({100 * right / total:.0f}%)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
