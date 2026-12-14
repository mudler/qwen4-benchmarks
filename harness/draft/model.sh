set -eu
curl -fSL --retry 4 -C - 'https://huggingface.co/mudler/Qwen4-35B-A3B-APEX-GGUF/resolve/17f573d037559d453433d03d220db4be3222565b/Qwen4-35B-A3B-APEX-I-Balanced.gguf' -o v2.gguf
echo '09e87cd53e9ea2416340bc17404f8b772cea8cc57706cb047ab9672cde30f0d0  v2.gguf' | sha256sum -c
