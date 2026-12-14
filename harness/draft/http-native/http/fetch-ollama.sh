#!/usr/bin/env bash
set -euo pipefail
export TMPDIR="$PWD"
case "$(uname -m)" in
  x86_64) arch=amd64; hash=cd138f8e33433ad7d5c227859e7dc04f6333e69fb1ad1729da5d972602064d7b ;;
  aarch64) arch=arm64; hash=3c1ea88ea926ff2996ded5d2062a4fca3cccde198b2b3997603b10d121a8be67 ;;
  *) exit 2 ;;
esac
mkdir -p ollama
f=ollama-linux-$arch.tar.zst
[[ -s "$f" ]] || curl -fLsS --retry 4 -C - "https://github.com/ollama/ollama/releases/download/v0.40.21/$f" -o "$f"
echo "$hash  $f" | sha256sum -c
tar --zstd -xf "$f" -C ollama
sha256sum ollama/bin/ollama
