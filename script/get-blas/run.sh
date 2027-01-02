#!/bin/bash
CUR=$PWD
mkdir -p install
test $? -eq 0 || exit $?
INSTALL_DIR=$PWD/install
cd ${MLC_BLAS_SRC_PATH}
# Benchmark flag sets (e.g. -ffast-math) break OpenBLAS's own tests.
unset CFLAGS CXXFLAGS FFLAGS FCFLAGS LDFLAGS
# OpenBLAS takes AOCC's flang for LLVM's, but it returns complex numbers through a hidden argument.
MAKE_ARGS=()
if [[ -n "${FC}" ]] && "${FC}" --version 2>/dev/null | head -1 | grep -q '^AMD flang'; then
  MAKE_ARGS=(F_COMPILER=FLANG)
fi
make "${MAKE_ARGS[@]}" -j${MLC_HOST_CPU_TOTAL_PHYSICAL_CORES}
test $? -eq 0 || exit $?
make "${MAKE_ARGS[@]}" PREFIX=$INSTALL_DIR install
test $? -eq 0 || exit $?
