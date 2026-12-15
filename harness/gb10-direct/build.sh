#!/usr/bin/env bash
# Archival replay only. Masked expert IDs (-1) can leave output rows unwritten.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
mkdir src stack
git -C "${LLAMA:?set LLAMA to a llama.cpp clone}" archive d6affb538d63b02a8d7166b8a0ff3a1add18d522 | tar xf - -C src
git -C "${LOCALAI:?set LOCALAI to a LocalAI clone}" archive afefec7eb9a389dea0f902e233c8cd8aa53c5e6c:backend/cpp/llama-cpp | tar xf - -C stack
ln -s ../src stack/llama.cpp
mkdir src/tools/grpc-server
(cd stack && bash prepare.sh)
patch --batch -F0 -d src -p1 < "$here/operator.diff"
(cd src && sha256sum -c "$here/modified.sha256")
sed -i '/^add_subdirectory(grpc-server)/d' src/tools/CMakeLists.txt
if [[ ${1:-} == --prepare-only ]]; then exit 0; fi

cmake -S src -B build -G Ninja -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=121a \
  -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_BUILD_SERVER=ON \
  -DLLAMA_BUILD_TESTS=ON -DCMAKE_BUILD_TYPE=Release
cmake --build build --target llama-server -j"${JOBS:-16}"
sha256sum build/bin/llama-server build/bin/libggml-cuda.so
