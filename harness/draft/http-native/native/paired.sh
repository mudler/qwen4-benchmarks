#!/usr/bin/env bash
# Usage: DEVICE=rtx5090 GGUF=v2.gguf bash paired.sh polystrata
set -euo pipefail
export DEVICE=${DEVICE:?Set DEVICE}
export ENGINE=${1:?Use polystrata, strata or basalt}
base=$(dirname "$0")
common=(--max-context 32768 --kv fp16 --serve)
for P in ${SLOTS:-1 4 8}; do
 for MODE in ${MODES:-off mtp};do
  export MODE P
  case "$ENGINE" in
    polystrata)
      export WEIGHTS=${WEIGHTS:-APEX-I-Balanced-v2}
      args=("${POLY:-poly/strata-poly}" --model "${GGUF:-v2.gguf}" --lookup 0)
      if [[ $MODE = off ]];then args+=(--no-draft --window 1)
      elif [[ $MODE = mtp ]];then args+=(--window 4 --mtp-window 4)
      else exit 2;fi
      if [[ $P != 1 ]];then
        args+=(--batch "$P")
        if [[ $MODE = mtp ]];then args+=(--batch-mtp=on);fi
      fi
      ;;
    strata)
      export WEIGHTS=Balanced+PLE-Q8_0
      export LD_LIBRARY_PATH="$PWD/strata:${LD_LIBRARY_PATH:-}"
      args=("${STRATA:-strata/strata-q4-lite}" --native Qwen4-35B-A3B-Balanced.strata --ple-gguf Qwen4-35B-A3B-PLE-Q8_0.gguf --lookup 0)
      if [[ $MODE = mtp ]];then
        if [[ $P != 1 ]];then echo "Strata BGEN cannot draft, skipping $P";continue;fi
        args+=(--mtp Qwen4-35B-A3B-MTP.strata --spec 3)
      elif [[ $MODE != off ]];then exit 2;fi
      if [[ $P != 1 ]];then args+=(--batch "$P");fi
      ;;
    basalt)
      export WEIGHTS=NVFP4
      arch=x64
      if [[ $(uname -m) = aarch64 ]];then arch=arm64;fi
      args=("${BASALT:-basalt/basalt-v0.7.3-linux-$arch/bin/basalt}" --model Qwen4-35B-A3B-NVFP4.basalt --suffix-draft 0 --prompt-cache 0 --ple-io ram)
      if [[ $MODE = off ]];then args+=(--spec 0)
      elif [[ $MODE = mtp ]];then args+=(--drafter mtp --spec 4)
      else exit 2;fi
      if [[ $P != 1 ]];then args+=(--max-running "$P");fi
      ;;
    *) exit 2 ;;
  esac
  out="${RESULTS:-results}/$ENGINE-$DEVICE-$WEIGHTS-$MODE"
  mkdir -p "$out"
  name="$out/p$P"
  test ! -e "$name.jsonl"
  sha256sum "${args[0]}" "$base"/ids.json >"$out"/hashes
  ldd "${args[0]}" >"$out"/ldd
  if grep 'not found' "$out"/ldd;then exit 2;fi
  nvidia-smi --query-gpu=name,driver_version,power.limit,memory.total,memory.used --format=csv >"$out"/device
  echo "Starting $name $(date -u)"
  python3 "$base/guard.py" "$name" timeout 720 python3 "$base/native.py" "${args[@]}" "${common[@]}" >"$name.jsonl" 2>"$name.log" || {
    tail -10 "$name.log";exit 3;
  }
  tail -1 "$name.jsonl"
 done
done
