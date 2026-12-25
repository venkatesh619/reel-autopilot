#!/usr/bin/env bash
# Downloads the free voice + face-detection models (about 350 MB) into ./models if missing.
set -euo pipefail
mkdir -p models; cd models
[ -s kokoro-v1.0.onnx ] || curl -fL --retry 4 -o kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
[ -s voices-v1.0.bin ] || curl -fL --retry 4 -o voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
[ -s yunet.onnx ] || curl -fL --retry 4 -o yunet.onnx https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
ls -la
