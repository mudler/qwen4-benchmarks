set -eu
export TMPDIR="$PWD"
export LD_LIBRARY_PATH=$PWD/build/bin:${LD_LIBRARY_PATH:-}
s=backend/cpp/llama-cpp/llama.cpp/tools/grpc-server
mkdir -p gen
protoc --grpc_out gen --cpp_out gen -I backend --plugin=protoc-gen-grpc="$(command -v grpc_cpp_plugin)" backend/backend.proto
incs="$(pkg-config --cflags grpc++ protobuf) -Igen -I$s -I$s/../.. -I$s/../../include -I$s/../../ggml/include -I$s/../../common -I$s/../../vendor -I$s/../../tools/mtmd"
libs="-Lbuild/bin -lllama-common -lllama -lmtmd -lggml -lggml-base -lggml-cpu -lgrpc++_reflection $(pkg-config --libs grpc++ protobuf absl_flags absl_flags_parse) -lz -ljpeg"
if [[ -f build/vendor/wuffs/libvendor-wuffs.a ]]; then libs="$libs build/vendor/wuffs/libvendor-wuffs.a"; fi
for x in gen/backend.pb.cc gen/backend.grpc.pb.cc $s/grpc-server.cpp; do
 obj=gen/$(basename "$x").o
 if [ ! -f "$obj" ];then ${CXX:-g++} -std=c++17 -O2 -DNDEBUG $incs -c "$x" -o "$obj";fi
done
${CXX:-g++} -o gen/grpc-server gen/*.o $libs -pthread -ldl
ldd gen/grpc-server > api.ldd
if grep "not found" api.ldd; then exit 1; fi
sha256sum gen/grpc-server
