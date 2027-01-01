#!/bin/bash

set -e

if [[ -z "${MLC_GROMACS_SRC_PATH}" ]]; then
    echo "GROMACS source not found!"
    exit 1
fi

SRC="${MLC_GROMACS_SRC_PATH}"
COMPILER_TAG="${MLC_COMPILER_FAMILY:-default}"
BUILD_DIR="${SRC}/build-${COMPILER_TAG}"
INSTALL_DIR="${SRC}/install-${COMPILER_TAG}"
rm -rf "${BUILD_DIR}"  # fresh dir so cmake re-detects the selected compiler
CORES="${MLC_HOST_CPU_TOTAL_PHYSICAL_CORES:-$(nproc)}"

echo "Building GROMACS..."
echo "Source: ${SRC}"
echo "Build directory: ${BUILD_DIR}"

mkdir -p "${BUILD_DIR}"
cd "${BUILD_DIR}"

# GROMACS 2023 uses uint64_t without including <cstdint>, which GCC 17 rejects.
export CXXFLAGS="${CXXFLAGS} -include cstdint"

cmake "${SRC}" \
    -DBLA_VENDOR=OpenBLAS \
    -DGMX_MPI=ON \
    -DGMX_OPENMP=ON \
    -DGMX_FFT_LIBRARY=fftw3 \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="${INSTALL_DIR}" \
    -DGMX_BUILD_OWN_FFTW=OFF

echo "Building GROMACS with ${CORES} cores..."
cmake --build . -j${CORES}

echo "Installing GROMACS..."
cmake --install .

echo "GROMACS built successfully."
