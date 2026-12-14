set -eu
export TMPDIR="$PWD" LD_LIBRARY_PATH="$PWD/build/bin:${LD_LIBRARY_PATH:-}"
mkdir -p checks
g++ -std=c++17 -O3 -Isrc/ggml/include -o test-routes test-fp4-routes.cpp -Lbuild/bin -lggml -lggml-base
bash compile-trace.sh
for arm in off routes gather bf16;do
(
  source arm.sh "down-$arm"
  export LLAMA_LOCALAI_FP4_ROUTES_TRACE=1
  python3 guard.py checks/ops-$arm build/bin/test-backend-ops test -b CUDA0 -o MUL_MAT_ID_W4A4 >checks/ops-$arm.log 2>&1 || echo "OPS-FAIL $arm"
  tail -6 checks/ops-$arm.log
  if [[ $arm != bf16 ]];then
    python3 guard.py checks/routes-$arm bash -c "exec ./test-routes >checks/$arm.bin" >checks/routes-$arm.log 2>&1 || echo "ROUTE-FAIL $arm"
    tail -4 checks/routes-$arm.log
    sha256sum checks/$arm.bin
  fi
)
done
for arm in routes gather;do cmp checks/off.bin checks/$arm.bin || echo "MISMATCH $arm";done
sha256sum checks/*.bin >checks/routes.sha
wc -c checks/*.bin >checks/routes.bytes
