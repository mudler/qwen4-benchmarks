set -eu
export TMPDIR="$PWD" LD_LIBRARY_PATH="$PWD/build/bin:${LD_LIBRARY_PATH:-}"
mkdir -p checks
echo 'd909d4900f9a7e3539be6cd0ecf0de3d40dfd1c96373c15b0f5cdee43b74ae50  v2.gguf' |sha256sum -c
g++ -std=c++17 -O3 -fopenmp -Isrc/ggml/include -o down down.cpp -Lbuild/bin -lggml-base
OMP_NUM_THREADS=12 ./down v2.gguf down.gguf |tee checks/down.log
test "$(grep -c 'converted 40' checks/down.log)" = 1
sha256sum down.gguf > checks/down.sha
python3 tensors.py v2.gguf > checks/mixed.csv
python3 tensors.py down.gguf > checks/down.csv
diff -u checks/{mixed,down}.csv || true
python3 verify.py v2.gguf down.gguf > checks/payloads.csv
