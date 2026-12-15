#!/usr/bin/env bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
suite=${1:?pass pro6000, pilot or down}
case "$suite" in pro6000|pilot|down) ;; *) exit 2 ;; esac
localai=eddf425eef756691fc656e743d13876649e1b37f
llama=467be7e230bcba3ba9464fd6b3e594b3c6ed1beb
mkdir ship stack
git -C "${LLAMA:?set LLAMA to a llama.cpp clone}" archive "$llama" | tar xf - -C ship
git -C "${LOCALAI:?set LOCALAI to a LocalAI clone}" archive "$localai:backend/cpp/llama-cpp" | tar xf - -C stack
ln -s ../ship stack/llama.cpp
mkdir ship/tools/grpc-server
(cd stack && sed 's/patch -d llama.cpp/patch --batch --fuzz=0 -d llama.cpp/' prepare.sh | bash -e)
patch --batch -F0 -d ship -p1 <stack/patches/tests/0114-direct-pack-tests.diff
(cd ship && sha256sum -c "$here/base.sha256")
sed -i '/^add_subdirectory(grpc-server)/d' ship/tools/CMakeLists.txt
build() {
    cmake --build build --target llama-server test-backend-ops -j"${JOBS:-8}"
}
if [[ ${2:-} != --prepare-only ]]; then
    cmake -S ship -B build -G Ninja -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120a-real \
        -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_BUILD_SERVER=ON \
        -DLLAMA_BUILD_TESTS=ON -DCMAKE_BUILD_TYPE=Release
    if [[ $suite != pilot ]]; then
        build
        mkdir prior
        cp -a build/bin prior/
    fi
fi
if [[ $suite != pilot ]]; then
    patch -d ship --batch -F0 -p1 <"$here/selector.diff"
    echo '92938aee66001544398459b8e71e7453f67c83d641ec13a7664694afb0aaa51a  ship/ggml/src/ggml-cuda/localai-direct-pack.cuh' | sha256sum -c
fi
if [[ $suite != pro6000 ]]; then
    patch -d ship --batch -F0 -p1 <"$here/$suite.diff"
fi
if [[ $suite == down ]]; then
    echo '61f5889fec828553f6c591315beeebd4e9d10c3eea00d841347f9da5f4441602  ship/ggml/src/ggml-cuda/mmq.cu' | sha256sum -c
fi
if [[ ${2:-} == --prepare-only ]]; then exit 0; fi
build
echo "$suite" >suite
