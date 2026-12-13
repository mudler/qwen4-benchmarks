#!/usr/bin/env bash
# Run from the directory with the extracted engines and model files.
set -euo pipefail
export DEVICE=${DEVICE:?Set DEVICE}
export ENGINE=${1:?Use polystrata, strata or basalt}
base=$(dirname "$0")
common=(--max-context 32768 --kv fp16 --serve)
case "$ENGINE" in
  polystrata)
    export WEIGHTS=${WEIGHTS:-APEX-I-Balanced-v2}
    args=(poly/strata-poly --model "${GGUF:?Set GGUF}" --no-draft --lookup 0 --window 1)
    ;;
  strata)
    export WEIGHTS=Balanced+PLE-Q8_0
    export LD_LIBRARY_PATH="$PWD/strata:${LD_LIBRARY_PATH:-}"
    args=(strata/strata-q4-lite --native Qwen4-35B-A3B-Balanced.strata --ple-gguf Qwen4-35B-A3B-PLE-Q8_0.gguf)
    ;;
  basalt)
    export WEIGHTS=NVFP4
    arch=x64
    if [[ $(uname -m) == aarch64 ]]; then arch=arm64; fi
    args=(basalt/basalt-v0.7.3-linux-"$arch"/bin/basalt --model Qwen4-35B-A3B-NVFP4.basalt --spec 0 --suffix-draft 0 --prompt-cache 0 --ple-io ram)
    ;;
  *) exit 2 ;;
esac
export OUT=${OUT:-"$ENGINE-$DEVICE-$WEIGHTS"}
mkdir -p "$OUT"
sha256sum "${args[0]}" "$base"/ids.json >"$OUT"/hashes
ldd "${args[0]}" >"$OUT"/ldd
if grep 'not found' "$OUT"/ldd; then exit 2; fi
nvidia-smi --query-gpu=name,driver_version,power.limit,memory.total,memory.used --format=csv >"$OUT"/device
bash "$base"/run-native.sh "${args[@]}" "${common[@]}"
