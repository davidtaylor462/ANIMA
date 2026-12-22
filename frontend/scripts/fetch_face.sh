#!/usr/bin/env bash
# MediaPipe Face Landmarker (Apache-2.0): the model and wasm files, served by the app itself.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p public/models public/wasm
cp node_modules/@mediapipe/tasks-vision/wasm/vision_wasm* public/wasm/
out=public/models/face_landmarker.task
curl -sSfL -o "$out.tmp" https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task
echo "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff  $out.tmp" | shasum -a 256 -c -
mv "$out.tmp" "$out"

# MediaPipe Selfie Segmenter (Apache-2.0): removes the background for Character Forge.
out=public/models/selfie_segmenter.tflite
curl -sSfL -o "$out.tmp" https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_segmenter/float16/latest/selfie_segmenter.tflite
echo "191ac9529ae506ee0beefa6b2c945a172dab9d07d1e802a290a4e4038226658b  $out.tmp" | shasum -a 256 -c -
mv "$out.tmp" "$out"
