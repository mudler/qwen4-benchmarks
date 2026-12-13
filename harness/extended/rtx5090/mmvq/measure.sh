#!/usr/bin/env bash
set -euo pipefail
here=$(dirname "$0")
kind=${1:?Use trace or timing}
case $kind in
  trace) flags=(--trace --rounds 0); states=(off on);;
  timing) flags=(--rounds 6); states=(off-a on off-b);;
  *) exit 2;;
esac
shift
if (( $# == 0 )); then set -- 1 4 8; fi
for n in "$@"; do
  case $n in
    1) key=MMVQ_GEOM; lengths=(512 4096 16384);;
    4|8) key=MOE_GROUP_SMALL; lengths=(512);;
    *) exit 2;;
  esac
  if [[ $kind = trace ]]; then lengths=(512); fi
  for state in "${states[@]}"; do
    name=mmvq-$kind-p$n-$state
    mode=0
    if [[ $state = on ]]; then mode=1; fi
    python3 "$here/guard.py" "$name" env "LLAMA_LOCALAI_$key=$mode" \
      python3 "$here/../bench.py" patched --name "$name" --slots "$n" \
      --lengths "${lengths[@]}" "${flags[@]}"
  done
done
