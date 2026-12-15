set -eu
cuda=$(dirname "$(dirname "$(readlink -f "$(command -v nvcc)")")")
hdr=$(find "${CUPTI_DIR:-$cuda}" -name cupti_activity.h|head -1)
lib=$(find "${CUPTI_DIR:-$cuda}" -name libcupti.so|head -1)
if ! test -n "$hdr" || ! test -n "$lib"; then
   echo 'CUPTI installation unavailable';exit 2
fi
kern=$(sed -nE 's/^} (CUpti_ActivityKernel[0-9]+);.*/\1/p' "$hdr"|tail -1)
mem=$(sed -nE 's/^} (CUpti_ActivityMemcpy[0-9]+);.*/\1/p' "$hdr"|tail -1)
test -n "$kern" && test -n "$mem"
echo "$kern $mem"
sed "s/(Kernel\*)/($kern*)/;s/(Transfer\*)/($mem*)/" cost.cpp >cost-gen.cpp
${CXX:-g++} -O2 -std=c++17 -fPIC -shared -I"$(dirname "$hdr")" -I"$cuda/include" -I"$cuda/targets/$(uname -m)-linux/include" cost-gen.cpp "$lib" -Wl,-rpath,"$(dirname "$lib")" -o cost.so
