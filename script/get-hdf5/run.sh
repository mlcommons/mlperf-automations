#!/bin/bash
set -e

TARBALL="hdf5-${MLC_HDF5_VERSION}.tar.gz"
wget -nv -O "${TARBALL}" "https://github.com/HDFGroup/hdf5/releases/download/hdf5_${MLC_HDF5_VERSION}/${TARBALL}"
echo "${MLC_HDF5_SHA256}  ${TARBALL}" | sha256sum -c -
rm -rf src build
mkdir src build
tar xf "${TARBALL}" -C src --strip-components=1 --no-same-owner
# The archive nests its files under "./hdf5-<version>/".
[[ -x src/configure ]] || { mv src src.tmp && mv "src.tmp/hdf5-${MLC_HDF5_VERSION}" src && rmdir src.tmp; }

MPI_BIN="${MLC_OPENMPI_INSTALL_PATH:+${MLC_OPENMPI_INSTALL_PATH}/bin/}"
cd build
# Fixed flags: this is a library, so the benchmark's flag set does not apply.
../src/configure --prefix="${MLC_HDF5_INSTALL_PATH}" --enable-parallel --enable-fortran --disable-shared --with-pic --disable-tests \
  CC="${MPI_BIN}mpicc" FC="${MPI_BIN}mpif90" CFLAGS=-O2 FCFLAGS=-O2 LDFLAGS=
make -j"${MLC_HOST_CPU_TOTAL_PHYSICAL_CORES:-$(nproc)}"
make install
