#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cuda_runtime_api.h>
#include <cxxabi.h>
#include <dlfcn.h>
static void record(const void *f, void **) {
  const char *name = nullptr;
  if (cudaFuncGetName(&name, f) != cudaSuccess || !name) return;
  if (!strstr(name, "mul_mat_q") && !strstr(name, "quantize_mmq_nvfp4") &&
      !strstr(name, "mm_ids") && !strstr(name, "mm_id")) return;
  int status;
  char *dem = abi::__cxa_demangle(name, nullptr, nullptr, &status);
  if (!dem) return;
  char *end = strstr(dem, ">(");
  if (end) *(end + 1) = 0;
  fprintf(stderr, "TRACE %s\n", dem);
  free(dem);
}
extern "C" cudaError_t cudaLaunchKernel(const void *f, dim3 g, dim3 b, void **a,
                                        size_t m, cudaStream_t s) {
  static auto real =
      (cudaError_t (*)(const void *, dim3, dim3, void **, size_t,
                       cudaStream_t))dlsym(RTLD_NEXT, "cudaLaunchKernel");
  record(f, a);
  return real(f, g, b, a, m, s);
}
extern "C" cudaError_t cudaLaunchKernelExC(const cudaLaunchConfig_t *cfg,
                                           const void *f, void **a) {
  static auto real =
      (cudaError_t (*)(const cudaLaunchConfig_t *, const void *, void **))dlsym(
          RTLD_NEXT, "cudaLaunchKernelExC");
  record(f, a);
  return real(cfg, f, a);
}
#include <cuda.h>
extern "C" cudaError_t __cudaLaunchKernel(cudaKernel_t f, dim3 g, dim3 b,
                                          void **a, size_t m, cudaStream_t s) {
  static auto real =
      (cudaError_t (*)(cudaKernel_t, dim3, dim3, void **, size_t,
                       cudaStream_t))dlsym(RTLD_NEXT, "__cudaLaunchKernel");
  const char *name = nullptr;
  if (cuKernelGetName(&name, reinterpret_cast<CUkernel>(f)) == CUDA_SUCCESS &&
      name &&
      (strstr(name, "quantize_mmq_nvfp4") || strstr(name, "mul_mat_q") ||
       strstr(name, "mul_mat_vec_q_moe")))
    fprintf(stderr, "TRACE %s\n", name);
  return real(f, g, b, a, m, s);
}
