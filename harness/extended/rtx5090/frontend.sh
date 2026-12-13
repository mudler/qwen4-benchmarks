#!/usr/bin/env bash
set -eu
model=${2:-v2.gguf}
app=$PWD/frontend
if [[ $model == Q8_0/* ]]; then app=$PWD/frontend-q8; fi
mkdir -p "$app"/{home,models,data,backends,gen,up,config}
if [[ $model == Q8_0/* ]]; then
    ln -sf "$PWD"/Q8_0/*.gguf "$app/models/"
    sed -e "s/v2.gguf/$(basename "$model")/" -e 's/lazy_mode:off/lazy_mode:auto/' qwen4.yaml > "$app/models/qwen4.yaml"
    echo "  - n_cpu_moe:9" >> "$app/models/qwen4.yaml"
else
    ln -sf "$PWD/v2.gguf" "$app/models/v2.gguf"
    cp qwen4.yaml "$app/models/"
fi
export HOME=$app/home TMPDIR=$app
export LD_LIBRARY_PATH=$PWD/deps/root/usr/lib/x86_64-linux-gnu:$PWD/build/bin
exec ./local-ai run --address "localhost:$1" --models-path "$app/models" --data-path "$app/data" --backends-path "$app/backends" --generated-content-path "$app/gen" --upload-path "$app/up" --localai-config-dir "$app/config" --external-grpc-backends "llama-cpp:$PWD/gen/grpc-server" --disable-web-ui --log-level debug
