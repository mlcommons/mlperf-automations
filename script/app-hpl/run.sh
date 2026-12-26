#!/bin/bash
set -e
VER="${MLC_HPL_VERSION:-2.3}"
TAG="${MLC_COMPILER_FAMILY:-default}"
ROOT="${PWD}"
SRC="${ROOT}/hpl-${VER}"
INSTALL="${ROOT}/install-${TAG}"
CORES="${MLC_HOST_CPU_TOTAL_PHYSICAL_CORES:-$(nproc)}"
if [[ ! -d "${SRC}" ]]; then
    wget -nv -c "https://www.netlib.org/benchmark/hpl/hpl-${VER}.tar.gz"
    # Under apptainer fakeroot, tar cannot restore archive owners.
    tar xzf "hpl-${VER}.tar.gz" --no-same-owner
fi
# HPL 2.3's autotools only build in-source; start from a pristine tree per compiler.
rm -rf "${SRC}-${TAG}" && cp -r "${SRC}" "${SRC}-${TAG}" && cd "${SRC}-${TAG}"
# Same approach as Spack's hpl@2.3 (+openmp): point configure's BLAS probe at the selected library.
sed -i "s|^libs10=.*|libs10='${MLC_BLAS_LIBS:--lopenblas}'|" configure
./configure CC=mpicc CFLAGS="-O3 -march=native -fopenmp" LDFLAGS="-fopenmp" --prefix="${INSTALL}"
make -j"${CORES}"
make install
echo "HPL built successfully."
