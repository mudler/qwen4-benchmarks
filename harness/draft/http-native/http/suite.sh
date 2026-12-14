#!/usr/bin/env bash
set -euo pipefail
export TMPDIR="$PWD"
engine=$1 weights=$2 trial=$3
mkdir -p runs
for slots in ${4:-1 4 8}; do
  for mode in ${5:-off mtp}; do
    for part in $([[ $engine = ollama && $slots = 1 ]] && echo '512 4096 16384' || echo all); do
      name="$trial-$engine-$weights-$mode-p$slots"
      if [[ $part != all ]]; then name="$name-$part"; fi
      echo "$name $(date -u)"
      test ! -e "runs/$name"
      python3 guard.py "$name" python3 http_trial.py "$name" "$engine" "$weights" "$mode" "$slots" "$part"
    done
  done
done
