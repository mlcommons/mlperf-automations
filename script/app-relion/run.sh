#!/bin/bash
set -e
SRC="${MLC_RELION_SRC_PATH:?RELION source not found}"
TAG="${MLC_COMPILER_FAMILY:-default}"
BUILD="${SRC}/build-${TAG}"
INSTALL="${SRC}/install-${TAG}"
CORES="${MLC_HOST_CPU_TOTAL_PHYSICAL_CORES:-$(nproc)}"
rm -rf "${BUILD}"
EXTRA_CXXFLAGS=""
# RELION 4.0.x has template-body errors in jaz/ that GCC >= 14 rejects by default.
[[ "${MLC_COMPILER_FAMILY:-gcc}" == "gcc" ]] && EXTRA_CXXFLAGS="-Wno-template-body"
# Kaveri spec: ~gui ~cuda ~ctffind ~mklfft +altcpu
cmake -S "${SRC}" -B "${BUILD}" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="${INSTALL}" \
    -DCMAKE_CXX_FLAGS="${CXXFLAGS:-} ${EXTRA_CXXFLAGS}" \
    -DGUI=OFF -DCUDA=OFF -DALTCPU=ON -DMKLFFT=OFF \
    -DFORCE_OWN_FFTW=OFF -DFORCE_OWN_TBB=OFF -DFETCH_WEIGHTS=OFF
cmake --build "${BUILD}" -j"${CORES}"
cmake --install "${BUILD}"
echo "RELION built successfully."
