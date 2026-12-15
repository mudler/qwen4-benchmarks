#!/usr/bin/env bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
base=74907abc7924d4b26ca8ee23abb9db9f955dd5e3
patch_commit=6b8409fcc6aa1d01b2f21239bc9d9302c25f9e6a
mkdir src stack
git -C "${LLAMA:?set LLAMA to a llama.cpp clone}" archive d6affb538d63b02a8d7166b8a0ff3a1add18d522 | tar xf - -C src
git -C "${LOCALAI:?set LOCALAI to a LocalAI clone}" archive "$base:backend/cpp/llama-cpp" | tar xf - -C stack
ln -s ../src stack/llama.cpp
mkdir src/tools/grpc-server
(cd stack && sed 's/patch -d llama.cpp/patch --batch --fuzz=0 -d llama.cpp/' prepare.sh | bash -e)
sed -i '/^add_subdirectory(grpc-server)/d' src/tools/CMakeLists.txt
cuda=ggml/src/ggml-cuda
tar -cf original.tar -C src "$cuda"/{mmq.cu,mmq.cuh,fusion.cu,localai-patch-report.cu}
for file in 0114-direct-pack.patch tests/0114-direct-pack-tests.diff; do
    git -C "$LOCALAI" show "$patch_commit:backend/cpp/llama-cpp/patches/$file" | patch --batch -F0 -d src -p1
done
(cd src && sha256sum -c "$here/modified.sha256")
if [[ ${1:-} == --prepare-only ]]; then exit 0; fi
cmake -S src -B build -G Ninja -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=121a \
    -DCMAKE_EXPORT_COMPILE_COMMANDS=ON -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_UI=OFF \
    -DLLAMA_BUILD_SERVER=ON -DLLAMA_BUILD_TESTS=ON -DCMAKE_BUILD_TYPE=Release
cmake --build build --target llama-server test-backend-ops -j"${JOBS:-16}"
sha256sum build/bin/llama-server build/bin/libggml-cuda.so
