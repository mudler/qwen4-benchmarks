#!/usr/bin/env bash
set -euo pipefail
H=$(dirname "$(realpath "$0")")
base=$H/../extended
if env | grep -E '^(LOCALAI_|LOCAL_AI_|LLAMA_|GGML_|PROBE_|LD_PRELOAD=)' >/dev/null; then
    echo "Remove serving overrides before replaying." >&2
    exit 1
fi
test -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)"
cp "$base/workload.sha256" "$H/qwen4.yaml" .
sha256sum --quiet -c workload.sha256
curl -fSL --retry 4 -C - \
    'https://huggingface.co/mudler/Qwen4-35B-A3B-APEX-GGUF/resolve/17f573d037559d453433d03d220db4be3222565b/Qwen4-35B-A3B-APEX-I-Balanced.gguf' -o v2.gguf
echo '09e87cd53e9ea2416340bc17404f8b772cea8cc57706cb047ab9672cde30f0d0  v2.gguf' | sha256sum -c
case "$(nvidia-smi --query-gpu=name --format=csv,noheader)" in
    "NVIDIA GeForce RTX 5090")
        device=--rtx5090
        models=(apex q8)
        cp "$base/rtx5090/q8.sha" .
        bash "$base/rtx5090/q8.sh" ;;
    "NVIDIA Thor") device=--thor; models=(apex) ;;
    "NVIDIA GB10") device=--gb10; models=(apex) ;;
    *) echo "Unsupported device" >&2; exit 2 ;;
esac
mkdir runs
launch() {
    local pair=$1 weights=$2 slots=$3 arm=$4 part=short name suffix=${5:-}
    if [[ $slots == 1 && $weights == apex ]]; then
        part=all
        if [[ $device == --rtx5090 ]]; then part=medium; fi
    fi
    if [[ $suffix == -long ]]; then part=long; fi
    for attempt in 1 2; do
        name="$weights-p$slots-$pair-$arm-$attempt$suffix"
        if python3 "$base/rtx5090/mmvq/guard.py" "$name" python3 "$H/trial.py" \
            "$name" "$arm" "$weights" "$slots" "$part"; then return 0; fi
        if [[ ! -s "$name-guard.json" ]]; then exit 2; fi
        if ! jq -e '.exit_status == 0 and .peak_other_gpu_processes == 0' "$name-guard.json"; then return 0; fi
    done
}
run_long() {
    for pair in a b; do
        arms=(release master)
        if [[ $pair == b ]]; then arms=(master release); fi
        for arm in "${arms[@]}"; do launch "$pair" apex 1 "$arm" -long; done
    done
}
for slots in '1 8' '4'; do
    if [[ $device == --rtx5090 && $slots == 4 ]]; then run_long; fi
    for pair in a b; do
        arms=(release master)
        if [[ $pair == b ]]; then arms=(master release); fi
        for model in "${models[@]}"; do
            for p in $slots; do
                for arm in "${arms[@]}"; do launch "$pair" "$model" "$p" "$arm"; done
            done
        done
    done
done
if [[ $device != --rtx5090 ]]; then run_long; fi
python3 "$H/collect.py" measurements --date "$(date -u +%F)" "$device" .
python3 "$H/summary.py" measurements
