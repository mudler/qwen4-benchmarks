CUDA_HOME=${CUDA_HOME:-$(dirname "$(dirname "$(command -v nvcc)")")}
g++ -shared -fPIC -o trace.so trace.cpp -I$CUDA_HOME/include -L$CUDA_HOME/lib64 -lcudart -lcuda -ldl
