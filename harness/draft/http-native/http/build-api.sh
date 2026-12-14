#!/usr/bin/env bash
# Run with the matching patched build in build/. Unpack dependencies locally.
set -euo pipefail
export TMPDIR="$PWD"
arch=$(dpkg --print-architecture)
triplet=$(gcc -dumpmachine)
case "$arch" in
  amd64) sha=645de8b76d58095fe75f5965d29fd383738c0f0e79dcde008404fe7846e8068b ;;
  arm64) sha=77055d82df1a71fabd884b4bd12bf8df3773cc14981eb10d9e0e621496692454 ;;
  *) exit 2 ;;
esac
mkdir -p deps/{lists/partial,archives/partial,root}
(
cd deps
args=(-o Dir::State::Lists="$PWD/lists" -o Dir::Cache="$PWD" -o Dir::Cache::archives="$PWD/archives" -o Debug::NoLocking=true -o Acquire::Languages=none)
apt-get "${args[@]}" update
apt-get "${args[@]}" install --download-only --no-install-recommends -y libgrpc++-dev libabsl-dev protobuf-compiler-grpc protobuf-compiler libprotobuf-dev libjpeg-dev zlib1g-dev libssl-dev
for f in archives/*.deb;do [[ -e "$f" ]] || continue; dpkg-deb -x "$f" root;done
)
[[ -s local-ai ]] || curl -fsSL --retry 4 https://github.com/mudler/LocalAI/releases/download/v5.2.0/local-ai-v5.2.0-linux-$arch -o local-ai
echo "$sha  local-ai" |sha256sum -c
chmod +x local-ai
localai=d946572e06c800d37da341cef4dd672adf343543
if [[ ! -f api-localai.tar.gz ]]; then
  curl -fsSL --retry 4 "https://codeload.github.com/mudler/LocalAI/tar.gz/$localai" |
    tar xz --strip-components=1 "LocalAI-$localai/backend/cpp/llama-cpp" "LocalAI-$localai/backend/backend.proto"
else
  tar xzf api-localai.tar.gz
fi
(
cd backend/cpp/llama-cpp
mkdir -p llama.cpp/tools/grpc-server
tar xzf ../../../llama.tar.gz -C llama.cpp
bash prepare.sh
)
set -eu
d=$PWD/deps/root/usr
export LD_LIBRARY_PATH=$d/lib/$triplet:$PWD/build/bin
export PKG_CONFIG_PATH=$d/lib/$triplet/pkgconfig
export PATH=$d/bin:$PATH
s=backend/cpp/llama-cpp/llama.cpp/tools/grpc-server
mkdir -p gen
protoc --grpc_out gen --cpp_out gen -I backend --plugin=protoc-gen-grpc="$(command -v grpc_cpp_plugin)" backend/backend.proto
incs="-I$d/include -I$d/include/$triplet -Igen -I$s -I$s/../.. -I$s/../../include -I$s/../../ggml/include -I$s/../../common -I$s/../../vendor -I$s/../../tools/mtmd"
libs="-L$d/lib/$triplet -Lbuild/bin -lllama-common -lllama -lmtmd -lggml -lggml-base -lggml-cpu -lgrpc++_reflection $(pkg-config --libs grpc++ protobuf absl_flags absl_flags_parse) -lz -ljpeg build/vendor/wuffs/libvendor-wuffs.a"
for x in gen/backend.pb.cc gen/backend.grpc.pb.cc $s/grpc-server.cpp; do
 obj=gen/$(basename "$x").o
 if [ ! -f "$obj" ];then ${CXX:-g++} -std=c++17 -O2 -DNDEBUG $incs -c "$x" -o "$obj";fi
done
${CXX:-g++} -o gen/grpc-server gen/*.o $libs -pthread -ldl
ldd gen/grpc-server > api.ldd
if grep "not found" api.ldd; then exit 1; fi
sha256sum local-ai gen/grpc-server
