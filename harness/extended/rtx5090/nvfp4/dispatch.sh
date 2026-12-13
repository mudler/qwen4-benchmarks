#!/usr/bin/env bash
# Run in the directory containing the mixed GGUF alias and the two builds.
set -euo pipefail
here=$(dirname "$0")
r=$(realpath "$here/..")
# Disable the patched-server argument inspection. Stock uses a different struct.
sed '/  if (strstr(dem, "mul_mat_vec_q<")) {/,/  } else/d' "$r/trace.cpp" >trace.cpp
bash "$r/compile-trace.sh"
# Debug verbosity logs each generated token. These are diagnostic runs only.
sed 's/"-lv", "4"/"-lv", "5"/g' "$r/bench.py" >trace-client.py
for arm in stock patched; do
  name=nv-dispatch-$arm
  python3 "$r/mmvq/guard.py" "$name" python3 trace-client.py "$arm" \
    --trace --name "$name" --rounds 0 --lengths 512
done
