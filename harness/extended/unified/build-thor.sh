#!/usr/bin/env bash
# Build the two Thor servers from source archives. Use a new directory.
set -eu
source_dir=${1:?Supply a new build directory}
mkdir "$source_dir"
cd "$source_dir"
stock=e571a692a21a9588bbd591c1f730f77cb2d8e963
localai=f68b93e738562f4f1066dde478330786b71ad1fb
git init -q upstream
git -C upstream fetch --depth 1 https://github.com/ggml-org/llama.cpp "$stock"
git -C upstream archive --prefix=stock/ "$stock" | tar xf -
git init -q frontend
git -C frontend fetch --depth 1 https://github.com/mudler/LocalAI "$localai"
git -C frontend archive --prefix=lai/ "$localai" backend/cpp/llama-cpp backend/backend.proto | tar xf -
backend=lai/backend/cpp/llama-cpp
cp -R stock "$backend/llama.cpp"
mkdir -p "$backend/llama.cpp/tools/grpc-server"
(cd "$backend" && bash prepare.sh)
# Ubuntu supplies the FindProtobuf CMake module.
sed -i 's/find_package(Protobuf CONFIG REQUIRED)/find_package(Protobuf REQUIRED)/' \
    "$backend/llama.cpp/tools/grpc-server/CMakeLists.txt"
flags=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=110
       -DBUILD_SHARED_LIBS=OFF -DLLAMA_CURL=OFF -DLLAMA_OPENSSL=OFF -DGGML_NATIVE=OFF)
cmake -S stock -B build-stock "${flags[@]}"
cmake -S "$backend/llama.cpp" -B build-lai "${flags[@]}"
cmake --build build-stock -j "${JOBS:-12}" --target llama-server
cmake --build build-lai -j "${JOBS:-12}" --target grpc-server
