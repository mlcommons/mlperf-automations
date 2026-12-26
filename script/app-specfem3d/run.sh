#!/bin/bash

set -e

if [[ -z "${MLC_SPECFEM3D_SRC_PATH}" ]]; then
    echo "SPECFEM3D source not found!"
    exit 1
fi

SRC="${MLC_SPECFEM3D_SRC_PATH}"
CORES="${MLC_HOST_CPU_TOTAL_PHYSICAL_CORES:-$(nproc)}"

cd "${SRC}"

# Bundled SCOTCH uses K&R "()" prototypes that GCC 15+ (C23 default) rejects.
CC="${CC:-gcc} -std=gnu17"
if [[ "${MLC_SPECFEM3D_SERIAL}" == "yes" ]]; then
    echo "Configuring SPECFEM3D (serial, no MPI)..."
    ./configure --without-mpi FC="${FC:-gfortran}" CC="${CC}"
else
    echo "Configuring SPECFEM3D (MPI)..."
    # configure checks mpi.h with plain CC; distro MPI headers are not on the default include path.
    MPI_INC=$({ mpicc --showme:compile || mpicc -show; } 2>/dev/null | tr ' ' '\n' | sed -n 's/^-I//p' | head -1)
    ./configure --with-mpi FC="${FC:-gfortran}" CC="${CC}" MPIFC=mpif90 ${MPI_INC:+MPI_INC="${MPI_INC}"}
fi

echo "Building SPECFEM3D with ${CORES} cores..."
# -ffpe-trap (added by configure) aborts on FP exceptions that fast-math flagsets can raise.
if [[ -n "${MLC_COMPILER_FLAGSET}" && "${MLC_COMPILER_FLAGSET}" != "default" ]]; then
    sed -i -E 's/-ffpe-trap=[a-z,]+//g' Makefile
fi
# decompose_mesh needs bundled SCOTCH headers before the parallel build starts.
make xscotch
make -j${CORES}

if [[ ! -x bin/xspecfem3D ]]; then
    echo "SPECFEM3D binary (xspecfem3D) not built"
    exit 1
fi

echo "SPECFEM3D built successfully."
