#!/usr/bin/env bash
# Download the Silero VAD model (pinned release) into backend/models/.
set -euo pipefail
dir="$(cd "$(dirname "$0")/.." && pwd)/models"
mkdir -p "$dir"
curl -fsSL -o "$dir/silero_vad.onnx" \
  https://raw.githubusercontent.com/snakers4/silero-vad/v6.3/src/silero_vad/data/silero_vad.onnx
