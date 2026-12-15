#!/usr/bin/env bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
if env | grep -E '^(LLAMA_|GGML_|PROBE_|LD_PRELOAD=|TRACE_COST=|PROFILE_LIB=|ORDERED=)' >/dev/null; then
    echo "Use a clean environment with no overrides for this replay." >&2
    exit 1
fi
test "$(nvidia-smi --query-gpu=name --format=csv,noheader)" = "NVIDIA GeForce RTX 5090"
test -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)"
isolate=0
if [[ ${1:-} == --isolate ]]; then
    test "$(cat revision)" = 37950c8d
    isolate=1
fi
mkdir runs excluded
sha256sum -c "$here/../extended/workload.sha256"
echo 'd909d4900f9a7e3539be6cd0ecf0de3d40dfd1c96373c15b0f5cdee43b74ae50  v2.gguf' | sha256sum -c | tee download.log
cp "$here/../extended/rtx5090/bench.py" client.py
patch --batch -F0 -p0 < "$here/client.diff"
if [[ $(cat revision) == 37950c8d ]]; then
    patch --batch -F0 -p0 < "$here/extra-warmup.diff"
fi
if (( isolate )); then
    sed -i 's/\[1, 2, 3\] if args.slots/[1, 2, 3]*2 if args.slots/' client.py
fi
cp "$here/../gb10-direct/cost.cpp" .
bash "$here/../gb10-direct/build-cost.sh"
for mode in 0 1; do
    unset LLAMA_LOCALAI_DIRECT_PACK
    if [[ $mode == 0 ]]; then export LLAMA_LOCALAI_DIRECT_PACK=0; fi
    LD_PRELOAD=./cost.so Q4_COST=runs/test$mode.trace \
        build/bin/test-backend-ops test -b CUDA0 -o LOCALAI_DIRECT_PACK 2>&1 | tee "test$mode.log"
    test "$(grep -c 'LOCALAI_DIRECT_PACK .* OK' "test$mode.log")" = 8
done
grep -q localai_zero_skipped runs/test1.trace
if grep -q localai_zero_skipped runs/test0.trace; then exit 1; fi
run() {
    local name=$1 slots=$2 rounds=$3
    shift 3
    unset ORDERED TRACE_COST LLAMA_LOCALAI_DIRECT_PACK
    export BINARY_TREE=build TG=128
    if [[ $name == 0* ]]; then
        if (( isolate )); then
            export LLAMA_LOCALAI_DIRECT_PACK=0
        else
            export BINARY_TREE=prior
        fi
    fi
    if [[ $name == *long* ]]; then export TG=512; fi
    if [[ $name == ?[ab]-* ]]; then export ORDERED=1; fi
    if [[ $name == *prof* ]]; then export TRACE_COST="$PWD/runs/$name/kernel.trace"; fi
    local attempt result
    for attempt in 1 2; do
        LD_LIBRARY_PATH="$PWD/$BINARY_TREE/bin:${LD_LIBRARY_PATH:-}" \
            python3 "$here/../extended/rtx5090/mmvq/guard.py" "$name" python3 client.py patched \
            --name "$name" --slots "$slots" --lengths "$@" --rounds "$rounds"
        if [[ -s runs/$name/kernel.trace ]]; then gzip -1 "runs/$name/kernel.trace"; fi
        result=0
        python3 "$here/measure.py" --check-launch "$name" || result=$?
        if (( result == 0 )); then return 0; fi
        if (( result != 3 )); then return "$result"; fi
        if (( attempt == 2 )) || [[ $name == *prof* && $isolate == 1 ]]; then return 0; fi
        mkdir "excluded/$name"
        mv "runs/$name" "$name-guard.json" "$name-cpu.log" "excluded/$name/"
    done
}
if (( isolate )); then
    for mode in 1 0; do
        for slots in 4 8; do run "$mode-prof-p$slots" "$slots" 3 512; done
    done
    for arm in 0a 1a 1b 0b 1c 0c 0d 1d 1e 0e 0f 1f; do run "$arm-p8" 8 6 512; done
else
    for mode in 0 1; do run "$mode-prof-p1" 1 1 4096 16384; done
    zgrep localai_zero_skipped runs/1-prof-p1/kernel.trace.gz >/dev/null
    for arm in 0a 1a 1b 0b 0c 1c 1d 0d; do run "$arm-p1" 1 3 4096 16384; done
    for slots in 4 8; do
        for arm in 1a 0a 0b 1b; do run "$arm-p$slots" "$slots" 3 512; done
    done
    for arm in 0c 1c 1d 0d; do run "$arm-long-p1" 1 2 4096; done
fi
python3 "$here/measure.py" . measurements
python3 "$here/summary.py" measurements
