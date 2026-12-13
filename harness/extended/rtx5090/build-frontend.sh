#!/usr/bin/env bash
# Run after reproduce.sh on Debian 13. Download and unpack dependencies locally.
set -euo pipefail
export TMPDIR="$PWD"
mkdir -p deps/{lists/partial,archives/partial,root}
(
cd deps
args=(-o Dir::State::Lists="$PWD/lists" -o Dir::Cache="$PWD" -o Dir::Cache::archives="$PWD/archives" -o Debug::NoLocking=true -o Acquire::Languages=none)
apt-get "${args[@]}" update
apt-get "${args[@]}" install --download-only --no-install-recommends -y libgrpc++-dev protobuf-compiler-grpc libprotobuf-dev libjpeg-dev zlib1g-dev libssl-dev
for f in archives/*.deb;do dpkg-deb -x "$f" root;done
)
curl -fsSL --retry 4 https://github.com/mudler/LocalAI/releases/download/v5.2.0/local-ai-v5.2.0-linux-amd64 -o local-ai
echo '645de8b76d58095fe75f5965d29fd383738c0f0e79dcde008404fe7846e8068b  local-ai' |sha256sum -c
chmod +x local-ai
localai=077f2948f49dbb8d9f506fdbba3e684d7332f082
curl -fsSL "https://codeload.github.com/mudler/LocalAI/tar.gz/$localai" |
  tar xz --strip-components=1 "LocalAI-$localai/backend/cpp/llama-cpp" "LocalAI-$localai/backend/backend.proto"
(
cd backend/cpp/llama-cpp
mkdir -p llama.cpp/tools/grpc-server
tar xzf ../../../llama.tar.gz -C llama.cpp --strip-components=1
bash prepare.sh
)
set -eu
d=$PWD/deps/root/usr
export LD_LIBRARY_PATH=$d/lib/x86_64-linux-gnu:$PWD/build/bin
export PKG_CONFIG_PATH=$d/lib/x86_64-linux-gnu/pkgconfig
export PATH=$d/bin:$PATH
s=backend/cpp/llama-cpp/llama.cpp/tools/grpc-server
mkdir -p gen
protoc --grpc_out gen --cpp_out gen -I backend --plugin=protoc-gen-grpc=$d/bin/grpc_cpp_plugin backend/backend.proto
incs="-I$d/include -I$d/include/x86_64-linux-gnu -Igen -I$s -I$s/../.. -I$s/../../include -I$s/../../ggml/include -I$s/../../common -I$s/../../vendor -I$s/../../tools/mtmd"
libs="-L$d/lib/x86_64-linux-gnu -Lbuild/bin -lllama-common -lllama -lmtmd -lggml -lggml-base -lggml-cpu -lgrpc++_reflection $(pkg-config --libs grpc++ protobuf absl_flags absl_flags_parse) -lz -ljpeg build/vendor/wuffs/libvendor-wuffs.a"
for x in gen/backend.pb.cc gen/backend.grpc.pb.cc $s/grpc-server.cpp; do
 obj=gen/$(basename "$x").o
 if [ ! -f "$obj" ];then g++ -std=c++17 -O2 -DNDEBUG $incs -c "$x" -o "$obj";fi
done
g++ -o gen/grpc-server gen/*.o $libs -pthread -ldl
ldd gen/grpc-server |grep 'not found' || true
