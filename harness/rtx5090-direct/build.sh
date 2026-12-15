#!/usr/bin/env bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
case "${1:-}" in
    6b8409fc)
        localai=6b8409fcc6aa1d01b2f21239bc9d9302c25f9e6a
        llama=d6affb538d63b02a8d7166b8a0ff3a1add18d522
        manifest=$here/../gb10-holdout/modified.sha256
        ;;
    37950c8d)
        localai=37950c8df08eb96e793f46e8f2a094daf1319dae
        llama=467be7e230bcba3ba9464fd6b3e594b3c6ed1beb
        manifest=$here/37950c8d.sha256
        ;;
    *) echo "Pass 6b8409fc or 37950c8d as the first argument" >&2; exit 1 ;;
esac
printf "%s\n" "$1" >revision
shift
mkdir ship stack
git -C "${LLAMA:?set LLAMA to a llama.cpp clone}" archive "$llama" | tar xf - -C ship
git -C "${LOCALAI:?set LOCALAI to a LocalAI clone}" archive "$localai:backend/cpp/llama-cpp" | tar xf - -C stack
ln -s ../ship stack/llama.cpp
mkdir ship/tools/grpc-server
(cd stack && sed 's/patch -d llama.cpp/patch --batch --fuzz=0 -d llama.cpp/' prepare.sh | bash -e)
patch --batch -F0 -d ship -p1 <stack/patches/tests/0114-direct-pack-tests.diff
(cd ship && sha256sum -c "$manifest")
sed -i '/^add_subdirectory(grpc-server)/d' ship/tools/CMakeLists.txt
apply_selector() {
    patch -d ship --batch --fuzz=0 -p1 <"$here/selector.diff"
    echo '7aa54f977417140f40e107bb37663d79287f3a057300f04142fd7cbeab9f460c  ship/ggml/src/ggml-cuda/localai-direct-pack.cuh' | sha256sum -c
}

if [[ ${1:-} == --isolate ]]; then
    test "$(cat revision)" = 37950c8d
    apply_selector
fi
if [[ ${1:-} != --prepare-only ]]; then
    cmake -S ship -B build -G Ninja -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120a-real \
        -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_BUILD_SERVER=ON \
        -DLLAMA_BUILD_TESTS=ON -DCMAKE_BUILD_TYPE=Release
    cmake --build build --target llama-server test-backend-ops -j"${JOBS:-10}"
    if [[ ${1:-} == --isolate ]]; then
        sha256sum build/bin/{libggml-cuda.so,libllama.so,llama-server} | tee build.sha256
        exit 0
    fi
    mkdir prior
    cp -a build/bin prior/
fi
apply_selector
if [[ ${1:-} == --prepare-only ]]; then exit 0; fi
cmake --build build --target llama-server test-backend-ops -j"${JOBS:-6}"
sha256sum {build,prior}/bin/{libggml-cuda.so,libllama.so,llama-server} | tee build.sha256
if cmp -s build/bin/libggml-cuda.so prior/bin/libggml-cuda.so; then exit 1; fi
