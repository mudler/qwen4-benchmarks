#ifdef NDEBUG
#error This converter requires assertions enabled
#endif
#include "ggml.h"
#include "gguf.h"
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <regex>
#include <string>
#include <vector>

// Convert only routed down projections. Keep all other payloads bit for bit.
int main(int argc, char **argv) {
    assert(argc == 3 && strcmp(argv[1], argv[2]));
    auto *src = gguf_init_from_file(argv[1], {true, nullptr});
    auto *dst = gguf_init_from_file(argv[1], {true, nullptr});
    auto *ctx = ggml_init({1<<20, nullptr, true});
    assert(src && dst && ctx);
    auto *in = fopen(argv[1],"rb");
    auto *out = fopen(argv[2],"wbx");
    assert(in && out);
    const int nt = gguf_get_n_tensors(src);
    const std::regex key("blk[.][0-9]+[.]ffn_down_exps[.]weight");
    std::vector<std::vector<float>> scales;
    std::vector<int> converted(nt,-1);
    for (int i=0; i<nt; i++) {
        const std::string name=gguf_get_tensor_name(src,i);
        if (!std::regex_match(name,key)) continue;
        const int64_t *ne=gguf_get_tensor_ne(src,i);
        assert(ne[3]==1 && ne[2]==256 && ne[0]%256==0 && gguf_get_tensor_type(src,i)==GGML_TYPE_Q5_K);
        std::string scale=name.substr(0,name.size()-6)+"scale";
        assert(gguf_find_tensor(src,scale.c_str())<0);
        auto *s=ggml_new_tensor_1d(ctx,GGML_TYPE_F32,ne[2]);
        ggml_set_name(s,scale.c_str());
        gguf_set_tensor_type(dst,name.c_str(),GGML_TYPE_NVFP4);
        gguf_add_tensor(dst,s);
        converted[i]=scales.size();
        scales.emplace_back(ne[2]);
    }
    assert(scales.size()==40 && gguf_write_to_file_ptr(dst,out,true));
    const auto src0=gguf_get_data_offset(src), dst0=gguf_get_meta_size(dst);
    std::vector<unsigned char> data(32<<20);
    const auto *q5=ggml_get_type_traits(GGML_TYPE_Q5_K), *fp4=ggml_get_type_traits(GGML_TYPE_NVFP4);
    double total_err=0,total_norm=0;
    for (int i=0;i<nt;i++) {
        assert(fseeko(in,src0+gguf_get_tensor_offset(src,i),SEEK_SET)==0);
        assert(fseeko(out,dst0+gguf_get_tensor_offset(dst,i),SEEK_SET)==0);
        const size_t size=gguf_get_tensor_size(src,i);
        if (converted[i]<0) {
            for (size_t j=0;j<size;) {
                const size_t bytes=std::min(data.size(),size-j);
                assert(fread(data.data(),1,bytes,in)==bytes);
                assert(fwrite(data.data(),1,bytes,out)==bytes);
                j+=bytes;
            }
            continue;
        }
        const int64_t *ne=gguf_get_tensor_ne(src,i);
        const int64_t count=ne[0]*ne[1];
        const size_t old_bytes=ggml_row_size(GGML_TYPE_Q5_K,count);
        const size_t new_bytes=ggml_row_size(GGML_TYPE_NVFP4,count);
        assert(old_bytes*ne[2]==size && new_bytes*ne[2]==gguf_get_tensor_size(dst,i));
        auto &scale=scales.at(converted[i]);
        std::vector<unsigned char> original(size), result(new_bytes*ne[2]);
        assert(fread(original.data(),1,size,in)==size);
        double err=0,norm=0;
        #pragma omp parallel for reduction(+:err,norm)
        for (int e=0;e<ne[2];e++) {
            std::vector<float> x(count), y(count);
            q5->to_float(original.data()+e*old_bytes,x.data(),count);
            float peak=0;
            for (float v : x) { assert(std::isfinite(v)); peak=std::max(peak,std::abs(v)); }
            // Reserve exponent 15. The pinned encoder rounds high E4M3 exponents to 448.
            scale[e]=peak==0 ? 1.f : peak/(6.f*240.f);
            for (float &v : x) v/=scale[e];
            fp4->from_float_ref(x.data(),result.data()+e*new_bytes,count);
            fp4->to_float(result.data()+e*new_bytes,y.data(),count);
            for (int64_t j=0;j<count;j++) {
                const double delta=(x[j]-y[j])*scale[e], value=x[j]*scale[e];
                err+=delta*delta;
                norm+=value*value;
            }
        }
        assert(std::isfinite(err) && norm>0);
        assert(fwrite(result.data(),1,result.size(),out)==result.size());
        total_err+=err;
        total_norm+=norm;
        printf("%s %zu -> %zu rel_l2 %.8f\n",gguf_get_tensor_name(src,i),size,result.size(),sqrt(err/norm));
        fflush(stdout);
    }
    for (int i=0;i<40;i++) {
        const size_t n=scales[i].size();
        assert(fseeko(out,dst0+gguf_get_tensor_offset(dst,nt+i),SEEK_SET)==0);
        assert(fwrite(scales[i].data(),sizeof(float),n,out)==n);
    }
    assert(fclose(in)==0 && fclose(out)==0);
    printf("converted 40 down projections; global rel_l2 %.8f\n",sqrt(total_err/total_norm));
    ggml_free(ctx);
    gguf_free(src);
    gguf_free(dst);
    auto *check=gguf_init_from_file(argv[2],{true,nullptr});
    assert(check && gguf_get_n_tensors(check)==nt+40);
    gguf_free(check);
}
