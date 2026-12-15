#!/usr/bin/env bash
# Archival replay only. Masked expert IDs (-1) can leave output rows unwritten.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
if env | grep -Eq "^(LLAMA_|GGML_|PROBE_|LD_PRELOAD=|TRACE_COST=|PROFILE_LIB=)"; then
    echo "Use a clean environment with no overrides for this replay." >&2
    exit 1
fi
mkdir runs
sha256sum -c "$here/../extended/workload.sha256"
sha256sum v2.gguf >model.log
grep '^d909d4900f9a7e3539be6cd0ecf0de3d40dfd1c96373c15b0f5cdee43b74ae50 ' model.log
cp "$here/../extended/rtx5090/bench.py" client.py
patch --batch -F0 -p0 < "$here/client.diff"
sed 's/"temperature": 0,/"temperature": 0.65,/' client.py >seeded.py
cp "$here/cost.cpp" .
bash "$here/build-cost.sh"

run() {
    local name=$1 slots=$2 rounds=$3
    shift 3
    PROBE_PACK=${name:0:1} python3 client.py patched --name "$name-p$slots" \
      --slots "$slots" --lengths "$@" --rounds "$rounds" --pilot auto
}
for mode in 0 1; do
    trace=runs/$mode-prof-p1/kernel.trace
    TRACE_COST="$trace" run "$mode-prof" 1 1 4096 16384
    gzip -1 "$trace"
done
GGML_CUDA_DISABLE_GRAPHS=1 run 2shadow 1 0 4096
test "$(grep -c 'PACK verify OK' runs/2shadow-p1/server.log)" = 78
for name in 0a 1a 1b 0b 0c 1c; do
    run "$name" 1 2 4096 16384
done
for slots in 4 8; do
    for name in 0a 1a 1b 0b; do
        run "$name" "$slots" 3 512
    done
done
for mode in 0 1; do
    PROBE_PACK=$mode python3 seeded.py patched --name "$mode-seeded-p1" \
      --lengths 4096 16384 --rounds 1 --pilot auto
done
python3 "$here/extract.py" . measurements
python3 "$here/summary.py" measurements
