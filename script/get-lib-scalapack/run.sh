#!/bin/bash
set -e

TARBALL="scalapack-${MLC_SCALAPACK_VERSION}.tar.gz"
wget -nv -O "${TARBALL}" "https://github.com/Reference-ScaLAPACK/scalapack/archive/refs/tags/v${MLC_SCALAPACK_VERSION}.tar.gz"
echo "${MLC_SCALAPACK_SHA256}  ${TARBALL}" | sha256sum -c -
rm -rf src build
mkdir src
tar xf "${TARBALL}" -C src --strip-components=1 --no-same-owner

MPI_BIN="${MLC_OPENMPI_INSTALL_PATH:+${MLC_OPENMPI_INSTALL_PATH}/bin/}"
# Fixed flags: this is a library, so the benchmark's flag set does not apply.
unset CFLAGS FFLAGS FCFLAGS LDFLAGS
# gnu17: its BLACS C code uses K&R prototypes, which C23 compilers reject.
cmake -S src -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
  -DBUILD_SHARED_LIBS=OFF -DSCALAPACK_BUILD_TESTS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
  -DMPI_C_COMPILER="$(command -v "${MPI_BIN}mpicc")" -DMPI_Fortran_COMPILER="$(command -v "${MPI_BIN}mpif90")" \
  -DCMAKE_C_FLAGS="-std=gnu17 -Wno-error=implicit-function-declaration" \
  -DBLAS_LIBRARIES="${MLC_BLAS_LIBS:--lopenblas}" -DLAPACK_LIBRARIES="${MLC_LAPACK_LIBS:--lopenblas}"
cmake --build build --target scalapack -j"${MLC_HOST_CPU_TOTAL_PHYSICAL_CORES:-$(nproc)}"
mkdir -p "${MLC_SCALAPACK_LIB_PATH}"
cp build/lib/libscalapack.a "${MLC_SCALAPACK_LIB_PATH}/"
