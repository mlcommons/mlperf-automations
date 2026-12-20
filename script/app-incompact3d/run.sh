#!/bin/bash
set -e
SRC="${MLC_INCOMPACT3D_SRC_PATH:?Incompact3d source not found}"
TAG="${MLC_COMPILER_FAMILY:-default}"
BUILD="${SRC}/build-${TAG}"
CORES="${MLC_HOST_CPU_TOTAL_PHYSICAL_CORES:-$(nproc)}"
rm -rf "${BUILD}"
if [[ -d "${SRC}/post_vtk" ]]; then
    cmake -S "${SRC}" -B "${BUILD}" \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_Fortran_COMPILER=mpif90
    cmake --build "${BUILD}" -j"${CORES}"
    if [[ ! -x "${BUILD}/bin/xcompact3d" ]]; then
        mkdir -p "${BUILD}/bin"
        cp "$(find "${BUILD}" -name xcompact3d -type f -perm -u+x | head -1)" "${BUILD}/bin/xcompact3d"
    fi
else
    # 4.x tags ship a broken CMake setup; their Makefile has no module dependencies, so build serially.
    make -C "${SRC}" clean
    make -C "${SRC}" FC=mpif90
    mkdir -p "${BUILD}/bin"
    mv "${SRC}/xcompact3d" "${BUILD}/bin/xcompact3d"
fi
# Post-processing library used by the Kaveri validation scripts.
[[ -d "${SRC}/Py4Incompact3D" ]] || git clone --depth 1 https://github.com/xcompact3d/Py4Incompact3D "${SRC}/Py4Incompact3D"
echo "Incompact3d built successfully."
