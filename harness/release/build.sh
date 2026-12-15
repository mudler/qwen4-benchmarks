#!/usr/bin/env bash
# Prepare one LocalAI API pair in a new directory.
set -euo pipefail
H=$(dirname "$(realpath "$0")")
table=$H/../../data/release/summary.json
: "${LOCALAI:?set LOCALAI to an absolute path to the LocalAI clone}"
case "$(uname -m)" in
    x86_64)
        gpu=120a-real
        arch=amd64
        sha=645de8b76d58095fe75f5965d29fd383738c0f0e79dcde008404fe7846e8068b ;;
    aarch64)
        case "$(nvidia-smi --query-gpu=name --format=csv,noheader)" in
            "NVIDIA Thor") gpu=110-real ;;
            "NVIDIA GB10") gpu=121a-real ;;
            *) exit 2 ;;
        esac
        arch=arm64
        sha=77055d82df1a71fabd884b4bd12bf8df3773cc14981eb10d9e0e621496692454 ;;
    *) exit 2 ;;
esac
export TMPDIR="$PWD"
for arm in release master; do
    mkdir "$arm"
    (
        cd "$arm"
        jq -er ".${arm}_sha" "$table" >version
        git -C "$LOCALAI" archive "$(cat version)" backend/cpp/llama-cpp backend/backend.proto | tar xf -
        s=backend/cpp/llama-cpp
        sed -n 's/^LLAMA_VERSION?=//p' "$s"/Makefile | head -1 >pin
        test "$(cat pin)" = "$(jq -er ".${arm}_pin" "$table")"
        mkdir -p "$s"/llama.cpp/tools/grpc-server
        curl -fLsS --retry 4 "https://codeload.github.com/ggml-org/llama.cpp/tar.gz/$(cat pin)" -o upstream.tgz
        tar xf upstream.tgz -C "$s"/llama.cpp --strip-components=1
        (cd "$s" && bash prepare.sh) >prepare.log
        sed -i '/add_subdirectory(grpc-server)/d' "$s/llama.cpp/tools/CMakeLists.txt"
    )
done
if [[ ${1:-} == --prepare-only ]]; then exit 0; fi
curl -fsSL --retry 4 "https://github.com/mudler/LocalAI/releases/download/v5.2.0/local-ai-v5.2.0-linux-$arch" -o release/local-ai
echo "$sha  release/local-ai" | sha256sum -c
chmod +x release/local-ai
master=$(cat master/version)
mkdir frontend
git -C "$LOCALAI" archive "$master" | tar xf - -C frontend
(
    cd frontend
    mkdir -p core/http/react-ui/dist pkg/grpc/proto
    touch core/http/react-ui/dist/index.html
    "${PROTOC_FOR_GO:-protoc}" --experimental_allow_proto3_optional -Ibackend/ --go_out=pkg/grpc/proto/ --go_opt=paths=source_relative \
        --go-grpc_out=pkg/grpc/proto/ --go-grpc_opt=paths=source_relative backend/backend.proto
    "${PROTOC_FOR_GO:-protoc}" -Ipkg/motion/proto --go_out=pkg/motion/proto --go_opt=paths=source_relative pkg/motion/proto/motion.proto
    GOTOOLCHAIN=go1.26.12 CGO_ENABLED=0 go build -p 5 -mod=readonly -tags nosqlite,purego_utp \
        -ldflags "-s -w -X github.com/mudler/LocalAI/internal.Commit=$master" -o ../master/local-ai ./cmd/local-ai
)
for arm in release master; do
    (
        cd "$arm"
        cmake -S backend/cpp/llama-cpp/llama.cpp -B build -G Ninja -DGGML_CUDA=ON \
            -DCMAKE_CUDA_ARCHITECTURES="$gpu" -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_UI=OFF \
            -DLLAMA_BUILD_SERVER=ON -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=OFF
        ninja -C build -j"${JOBS:-10}" llama-common mtmd
        bash "$H/link.sh"
        sha256sum local-ai gen/grpc-server build/bin/libggml-cuda.so
    )
done
