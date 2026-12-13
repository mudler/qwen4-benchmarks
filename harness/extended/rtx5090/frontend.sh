#!/usr/bin/env bash
set -eu
app=$PWD/frontend
mkdir -p "$app"/{home,models,data,backends,gen,up,config}
ln -sf "$PWD/v2.gguf" "$app/models/v2.gguf"
cp qwen4.yaml "$app/models/"
export HOME=$app/home TMPDIR=$app
export LD_LIBRARY_PATH=$PWD/deps/root/usr/lib/x86_64-linux-gnu:$PWD/build/bin
exec ./local-ai run --address "localhost:$1" --models-path "$app/models" --data-path "$app/data" --backends-path "$app/backends" --generated-content-path "$app/gen" --upload-path "$app/up" --localai-config-dir "$app/config" --external-grpc-backends "llama-cpp:$PWD/gen/grpc-server" --disable-web-ui --log-level debug
