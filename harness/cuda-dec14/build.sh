#!/usr/bin/env bash
# Run once in a new directory per backend revision.
set -euo pipefail
: "${LLAMA:?llama.cpp clone required}" "${LOCALAI:?LocalAI clone required}" "${ARCH:?CUDA architecture required}"
rev=${1:?LocalAI commit required}
pin=d6affb538d63b02a8d7166b8a0ff3a1add18d522
harness=$(cd "$(dirname "$0")/.." && pwd)
export TMPDIR="$PWD"
mkdir src
git -C "$LLAMA" archive --format=tar.gz "$pin" >llama.tar.gz
git -C "$LOCALAI" archive --format=tar.gz "$rev" backend/cpp/llama-cpp backend/backend.proto >api-localai.tar.gz
tar xf llama.tar.gz -C src
mkdir stack
tar xf api-localai.tar.gz -C stack
if [[ -n ${EXTRA:-} ]]; then
    cp "$EXTRA" stack/backend/cpp/llama-cpp/patches/9999-extra.patch
    tar czf api-localai.tar.gz -C stack backend
fi
(
    cd stack/backend/cpp/llama-cpp
    ln -s "$TMPDIR/src" llama.cpp
    sed '/^## Apple/,$d' prepare.sh | bash -e
)
cmake -S src -B build -G Ninja -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES="$ARCH" \
      -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_BUILD_SERVER=ON \
      -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=OFF
ninja -C build -j"${J:-8}" llama-server
if [[ ${API:-0} == 1 ]]; then
    ninja -C build -j"${J:-8}" mtmd
    bash "$harness/draft/http-native/http/build-api.sh"
fi
sha256sum build/bin/llama-server build/bin/libggml-cuda.so
