set -eu
file=Qwen4-35B-A3B-NVFP4.basalt
curl -fSL --retry 4 -C - "https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/resolve/4fb875b2d5464e9e0db9071a43d78f9786720b03/$file" -o "$file"
echo "09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0  $file"|sha256sum -c
