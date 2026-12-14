set -eu
export TMPDIR="$PWD"
if [ ! -d src ];then
 tar xf localai.tar.gz
 mkdir src
 tar xf llama.tar.gz -C src
 for f in patches/*.patch; do patch --batch -F0 -d src -p1 < "$f"; done >applied.log
 cp serving_policy.h prompt_cache_policy.h draft_policy.h ngram_gate.h mtp_lookup.h src/tools/server/
 cp draft_vocab_policy.h moe_stream_policy.h engram_fit.h engram_metadata.h engram_placement.h src/common/
 cp moe_stream_io.h src/src/
fi
cmake -S src -B build -G Ninja -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES="${ARCH:-120}" -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_BUILD_SERVER=ON -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=OFF
ninja -C build -j"${J:-12}" llama-server llama-perplexity test-backend-ops
sha256sum build/bin/llama-server build/bin/llama-perplexity build/bin/libggml-cuda.so
