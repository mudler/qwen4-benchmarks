#!/usr/bin/env bash
# Run in a new directory with CUDA 13.2, GNU patch, CMake 4.5.1 and Ninja 1.13.2.
set -euo pipefail
export TMPDIR="$PWD"
localai=077f2948f49dbb8d9f506fdbba3e684d7332f082
pin=87fc32a540247fdf74e0f34ed534b6790ed2501b
curl -fsSL "https://codeload.github.com/mudler/LocalAI/tar.gz/$localai" |
  tar xz --strip-components=4 "LocalAI-$localai/backend/cpp/llama-cpp"
curl -fsSL "https://codeload.github.com/ggml-org/llama.cpp/tar.gz/$pin" -o llama.tar.gz
mkdir stock src
for d in stock src; do tar xzf llama.tar.gz -C "$d" --strip-components=1; done
for file in patches/*.patch; do patch --batch -F0 -d src -p1 < "$file"; done
bash headers.sh
flags=(-G Ninja -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120 -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_BUILD_SERVER=ON -DCMAKE_BUILD_TYPE=Release)
cmake -S src -B build "${flags[@]}"
ninja -C build -j12 llama-server
cmake -S stock -B native "${flags[@]}"
ninja -C native -j12 llama-server
curl -fsSL --retry 4 'https://huggingface.co/mudler/Qwen4-35B-A3B-APEX-GGUF/resolve/17f573d037559d453433d03d220db4be3222565b/Qwen4-35B-A3B-APEX-I-Balanced.gguf' -o v2.gguf
echo '09e87cd53e9ea2416340bc17404f8b772cea8cc57706cb047ab9672cde30f0d0  v2.gguf' | sha256sum -c
