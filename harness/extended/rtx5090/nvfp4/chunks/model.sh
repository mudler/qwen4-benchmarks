set -eu
curl -fSL --retry 4 -C - https://huggingface.co/WhiskyAKM/Qwen4-35B-A3B-NVFP4-GGUF/resolve/7bf7807b760670652d8f68e5255837e0e063e46a/qwen4-35b-a3b-iq4_nl-nvfp4.gguf -o v2.gguf
echo 'd909d4900f9a7e3539be6cd0ecf0de3d40dfd1c96373c15b0f5cdee43b74ae50  v2.gguf' | sha256sum -c
