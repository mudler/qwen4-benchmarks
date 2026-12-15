#include <cupti.h>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <mutex>
#include <string>
#include <unordered_map>
#include <cxxabi.h>
#include <cstring>
// Record kernel activity with CUDA graphs enabled.
struct Tracker {
    FILE *f;
    std::mutex lock;
    std::unordered_map<std::string,unsigned> names;
    Tracker():f(fopen(getenv("Q4_COST"),"w")){ if(!f) std::abort(); setvbuf(f,nullptr,_IOFBF,1024*1024); }
    void anchor() {
        struct timespec clk; uint64_t stamp;
        cuptiGetTimestamp(&stamp);
        clock_gettime(CLOCK_MONOTONIC, &clk);
        fprintf(f,"A %llu %llu\n",(unsigned long long)stamp,(unsigned long long)clk.tv_sec*1000000000+clk.tv_nsec);
    }
};
static Tracker *p;
static void check(CUptiResult status) {
    if (status==CUPTI_SUCCESS) return;
    const char *why=nullptr;
    cuptiGetResultString(status,&why);
    fprintf(stderr,"cost failed: %d %s\n",(int)status,why?why:"unknown");
    std::abort();
}
static void CUPTIAPI allocate(uint8_t **buf,size_t *size,size_t *n){
    *size=8*1024*1024; *n=0; *buf=(uint8_t*)malloc(*size);
}
static void CUPTIAPI collect(CUcontext context,uint32_t sid,uint8_t *buf,size_t,size_t n){
    std::lock_guard<std::mutex> l(p->lock);
    CUpti_Activity *r=nullptr;
    while(n) {
        auto res=cuptiActivityGetNextRecord(buf,n,&r);
        if(res==CUPTI_ERROR_MAX_LIMIT_REACHED) break;
        check(res);
        if(r->kind==CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL || r->kind==CUPTI_ACTIVITY_KIND_KERNEL){
            auto *k=(Kernel*)r;
            auto [it,added]=p->names.emplace(k->name?k->name:"unknown",p->names.size());
            if(added){
                int status; char *s=abi::__cxa_demangle(it->first.c_str(),nullptr,nullptr,&status);
                fprintf(p->f,"N %u %s\n",it->second,s?s:it->first.c_str()); free(s);
            }
            fprintf(p->f,"K %llu %llu %u %u %d %d %d %d %d %d\n",(unsigned long long)k->start,(unsigned long long)(k->end-k->start),it->second,k->streamId,k->gridX,k->gridY,k->gridZ,k->blockX,k->blockY,k->blockZ);
        } else if(r->kind==CUPTI_ACTIVITY_KIND_MEMCPY){
            auto *m=(Transfer*)r;
            fprintf(p->f,"M %llu %llu %d %u %llu\n",(unsigned long long)m->start,(unsigned long long)(m->end-m->start),(int)m->copyKind,m->streamId,(unsigned long long)m->bytes);
        }
    }
    size_t lost=0;
    auto status=cuptiActivityGetNumDroppedRecords(context,sid,&lost);
    if(status!=CUPTI_SUCCESS||lost) fprintf(p->f,"L %zu %d\n",lost,(int)status);
    fflush(p->f);
    free(buf);
}
static void finish(){
    cuptiActivityFlushAll(0);
    std::lock_guard<std::mutex> l(p->lock);
    p->anchor();fflush(p->f);
}
__attribute__((constructor)) static void activate(){
    if(!getenv("Q4_COST"))return;
    p=new Tracker();
    check(cuptiActivityRegisterCallbacks(allocate,collect));
    check(cuptiActivityEnable(CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL));
    check(cuptiActivityEnable(CUPTI_ACTIVITY_KIND_MEMCPY));
    p->anchor();atexit(finish);
}
