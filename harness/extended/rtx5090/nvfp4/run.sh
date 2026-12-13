#!/usr/bin/env bash
# Run in a new directory. See README.md for the model alias and inputs.
set -euo pipefail
here=$(dirname "$0")
r=$(realpath "$here/..")
guard=$r/mmvq/guard.py
echo 'd909d4900f9a7e3539be6cd0ecf0de3d40dfd1c96373c15b0f5cdee43b74ae50  v2.gguf' | sha256sum -c
for engine in "$@"; do
  case $engine in
    stock|patched)
      for p in 1 4 8; do
        lengths=(512)
        if [[ $p == 1 ]]; then lengths=(512 4096 16384); fi
        name=nv-$engine-p$p
        python3 "$guard" "$name" python3 "$r/bench.py" "$engine" \
          --slots "$p" --lengths "${lengths[@]}" --name "$name"
      done
      ;;
    localai)
      cp "$r"/{frontend.sh,qwen4.yaml} .
      python3 "$guard" nv-localai-p1 python3 "$r/bench.py" localai --name nv-localai-p1
      for p in 4 8; do
        python3 "$guard" "nv-localai-p$p" bash "$r/frontend/burst.sh" "$p"
      done
      ;;
    polystrata)
      DEVICE=rtx5090 WEIGHTS=NVFP4-GGUF GGUF=v2.gguf OUT=nv-poly \
        python3 "$guard" nv-poly bash "$r/../native/launch.sh" polystrata
      ;;
    *) exit 2;;
  esac
done
