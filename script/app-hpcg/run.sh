#!/bin/bash
set -e
SRC="${MLC_HPCG_SRC_PATH:?HPCG source not found}"
TAG="${MLC_COMPILER_FAMILY:-default}"
BUILD="${SRC}/build-${TAG}"
INSTALL="${SRC}/install-${TAG}"
CORES="${MLC_HOST_CPU_TOTAL_PHYSICAL_CORES:-$(nproc)}"
# HPCG 3.1's default(none) omits a const loop bound that GCC >= 9 requires to be listed.
sed -i 's/#pragma omp parallel default(none) shared(local_residual, v1v, v2v)/#pragma omp parallel shared(local_residual, v1v, v2v)/' "${SRC}/src/ComputeResidual.cpp"
rm -rf "${BUILD}" && mkdir -p "${BUILD}" && cd "${BUILD}"
# HPCG 3.1 has no CMake build; use its MPI+OpenMP make setup with the MPI C++ wrapper.
"${SRC}/configure" MPI_GCC_OMP
make -j"${CORES}" CXX=mpicxx
mkdir -p "${INSTALL}/bin"
cp bin/xhpcg "${INSTALL}/bin/xhpcg"
echo "HPCG built successfully."
