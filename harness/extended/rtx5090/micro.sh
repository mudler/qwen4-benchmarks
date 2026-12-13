set -eu
bash compile-trace.sh
for value in 0 1;do
 LD_PRELOAD=$PWD/trace.so LLAMA_LOCALAI_LI_SMALL_TILE=$value build/bin/test-backend-ops test -b CUDA0 -o LIGHTNING_INDEXER -p 'nh=4,kv=8192,nb=(2|4|6),ns=1' >li-$value.log 2>&1
done
for rep in 0 1 2 3 4 5 6;do
 for value in 0 1;do
   if [ "$rep-$value" = "6-1" ];then break;fi
   LLAMA_LOCALAI_LI_SMALL_TILE=$value build/bin/test-backend-ops perf -b CUDA0 -o LIGHTNING_INDEXER -p 'nh=4,kv=(8192|32768),nb=(1|4|6),ns=1,nm=1,type_K=f32' >li-$rep-$value.log 2>&1
 done
done
