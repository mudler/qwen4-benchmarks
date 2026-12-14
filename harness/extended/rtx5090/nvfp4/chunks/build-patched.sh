set -euo pipefail
export TMPDIR="$PWD"
localai=077f2948f49dbb8d9f506fdbba3e684d7332f082
pin=87fc32a540247fdf74e0f34ed534b6790ed2501b
if [[ ! -s localai.tar.gz ]]; then
  curl -fsSL "https://codeload.github.com/mudler/LocalAI/tar.gz/$localai" |
    tar xz --strip-components=4 "LocalAI-$localai/backend/cpp/llama-cpp"
else
  tar xzf localai.tar.gz
fi
mkdir src
if [[ ! -s llama.tar.gz ]]; then
  curl -fsSL "https://codeload.github.com/ggml-org/llama.cpp/tar.gz/$pin" |
    tar xz -C src --strip-components=1
else
  tar xzf llama.tar.gz -C src
fi
for file in patches/*.patch; do patch --batch -F0 -d src -p1 < "$file"; done
bash headers.sh
cmake -S src -B build -G Ninja -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120 \
  -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_BUILD_SERVER=ON -DCMAKE_BUILD_TYPE=Release
ninja -C build -j12 llama-server
sha256sum build/bin/llama-server
