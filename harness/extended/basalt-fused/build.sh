set -eu
export TMPDIR="$PWD"
mkdir -p src
curl -fsSL --retry 4 https://codeload.github.com/jesdga95/basalt/tar.gz/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af -o source.tgz
tar -C src --strip-components=1 -xf source.tgz
patch -F0 -p1 -d src <instrument.diff
cmake -G Ninja -S src -B build -DCMAKE_CUDA_ARCHITECTURES=120 -DCMAKE_BUILD_TYPE=Release -DBASALT_MODELS=qwen4exp -DBUILD_TESTING=OFF
ninja -C build -j11 basalt
sha256sum src/bin/basalt
