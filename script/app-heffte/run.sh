#!/bin/bash
set -e
SRC="${MLC_HEFFTE_SRC_PATH:?HeFFTe source not found}"
TAG="${MLC_COMPILER_FAMILY:-default}"
BUILD="${SRC}/build-${TAG}"
CORES="${MLC_HOST_CPU_TOTAL_PHYSICAL_CORES:-$(nproc)}"
rm -rf "${BUILD}"
# speed3d_{r2c,c2c} live in benchmarks/, which HeFFTe only configures with testing enabled.
cmake -S "${SRC}" -B "${BUILD}" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_CXX_COMPILER=mpicxx \
    -DBUILD_SHARED_LIBS=ON \
    -DHeffte_ENABLE_FFTW=ON \
    -DHeffte_ENABLE_AVX=ON \
    -DHeffte_ENABLE_TESTING=ON
cmake --build "${BUILD}" -j"${CORES}" --target speed3d_r2c speed3d_c2c
test -x "${BUILD}/benchmarks/speed3d_r2c"
echo "HeFFTe built successfully."
