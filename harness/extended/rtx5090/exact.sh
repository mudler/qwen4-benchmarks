set -eu
export PATH=$PWD/tools/bin:$PATH PYTHONPATH=$PWD/tools
bash compile-trace.sh
ninja -C build -j1 test-backend-ops
for value in 0 1;do
 for op in HC_NORM_MIX HC_NORM_MIX_EXACT;do
    LD_PRELOAD=$PWD/trace.so LLAMA_LOCALAI_HC_NORM=$value build/bin/test-backend-ops test -b CUDA0 -o "$op" >"$op-$value.log" 2>&1
 done
done
