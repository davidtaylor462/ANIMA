#!/usr/bin/env bash
# all-MiniLM-L6-v2, int8 ONNX (Apache-2.0, sentence-transformers), pinned.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models/minilm
base=https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41
fetch() {
  curl -sSfL -o "models/minilm/$2.tmp" "$base/$1"
  echo "$3  models/minilm/$2.tmp" | shasum -a 256 -c -
  mv "models/minilm/$2.tmp" "models/minilm/$2"
}
fetch onnx/model_qint8_arm64.onnx model.onnx 4278337fd0ff3c68bfb6291042cad8ab363e1d9fbc43dcb499fe91c871902474
fetch tokenizer.json tokenizer.json be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037
