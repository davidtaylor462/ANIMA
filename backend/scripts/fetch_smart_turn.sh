#!/usr/bin/env bash
# Smart Turn v3.2 CPU model (BSD-2, pipecat-ai/smart-turn-v3).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models
out=models/smart-turn-v3.2-cpu.onnx
curl -sSfL -o "$out.tmp" https://huggingface.co/pipecat-ai/smart-turn-v3/resolve/main/smart-turn-v3.2-cpu.onnx
echo "2bb026316b14a660486a75b1733cd3fbab8c2fd0314dc9af7be49f8cca967e4f  $out.tmp" | shasum -a 256 -c -
mv "$out.tmp" "$out"
