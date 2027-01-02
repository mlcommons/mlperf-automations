#!/bin/bash

set -e

if [[ -z "${MLC_CP2K_SRC_PATH}" ]]; then
    echo "CP2K source not found!"
    exit 1
fi

CUR=$PWD
INSTALL_DIR=$CUR/install

CORES="${MLC_HOST_CPU_TOTAL_PHYSICAL_CORES:-$(nproc)}"

# Clean build if requested
if [[ "${MLC_CP2K_CLEAN_BUILD}" == "true" ]]; then
    echo "Clean build requested. Removing build and toolchain install dirs..."
    rm -rf "${INSTALL_DIR}"
    rm -rf "$(realpath "${MLC_CP2K_SRC_PATH}")/build"
    rm -rf "$(realpath "${MLC_CP2K_SRC_PATH}/tools/toolchain")/build"
    rm -rf "$(realpath "${MLC_CP2K_SRC_PATH}/tools/toolchain")/install"
fi

mkdir -p ${INSTALL_DIR}

echo "Building CP2K with compiler: ${MLC_CP2K_COMPILER:-gcc}"
echo "  CC:  ${MLC_CP2K_CC}"
echo "  CXX: ${MLC_CP2K_CXX}"
echo "  FC:  ${MLC_CP2K_FC}"

# Set compiler environment variables for cmake and toolchain
export CC="${MLC_CP2K_CC}"
export CXX="${MLC_CP2K_CXX}"
export FC="${MLC_CP2K_FC}"

# Prepend compiler bin dir to PATH so the toolchain finds the correct clang/clang++/flang
COMPILER_BIN_DIR="$(dirname "${MLC_CP2K_CC}")"
export PATH="${COMPILER_BIN_DIR}:${PATH}"

TOOLCHAIN_DIR="$(realpath "${MLC_CP2K_SRC_PATH}/tools/toolchain")"
cd "${TOOLCHAIN_DIR}"

# Set flags for the toolchain installer to find our custom OpenBLAS
export CPPFLAGS="-I${MLC_BLAS_INC}"
export LDFLAGS="-L$(dirname ${MLC_BLAS_LIB})"

# Build toolchain arguments
# These are not enabled in the CP2K build below, and not every compiler can build them.
TOOLCHAIN_ARGS="--with-openblas=system --with-elpa=no --with-cosma=no --with-sirius=no --with-tblite=no"
# libxs crashes AOCC's flang and LLVM's flang rejects it, so no compiler gets its faster matrix kernels.
TOOLCHAIN_ARGS="${TOOLCHAIN_ARGS} --with-libxs=no"

# Add compiler-specific toolchain args
if [[ "${MLC_CP2K_COMPILER}" == "aocc" || "${MLC_CP2K_COMPILER}" == "llvm" ]]; then
    TOOLCHAIN_ARGS="${TOOLCHAIN_ARGS} --with-amd"
    # Same Open MPI as the other apps, built with this compiler.
    TOOLCHAIN_ARGS="${TOOLCHAIN_ARGS} --with-mpich=no --with-openmpi=${MLC_OPENMPI_INSTALL_PATH}"
    # DBCSR: classic flang can't build mpi_f08.mod; disable USE_MPI_F08
    sed -i 's/-DUSE_MPI=ON -DUSE_MPI_F08=ON/-DUSE_MPI=ON -DUSE_MPI_F08=OFF/' \
        "${TOOLCHAIN_DIR}/scripts/stage9/install_dbcsr.sh"
    # CP2K does not use DBCSR's C API, which LLVM's flang rejects.
    sed -i 's/-DWITH_EXAMPLES=NO/-DWITH_EXAMPLES=NO -DWITH_C_API=OFF/' \
        "${TOOLCHAIN_DIR}/scripts/stage9/install_dbcsr.sh"
elif [[ "${MLC_CP2K_COMPILER}" == "oneapi" ]]; then
    TOOLCHAIN_ARGS="${TOOLCHAIN_ARGS} --with-intel"
fi

# For AOCC/LLVM: set MPI_HOME so cmake FindMPI finds the matching Open MPI
# instead of the system one whose Fortran modules are incompatible with flang
if [[ "${MLC_CP2K_COMPILER}" == "aocc" || "${MLC_CP2K_COMPILER}" == "llvm" ]]; then
    export MPI_HOME="${MLC_OPENMPI_INSTALL_PATH}"
    export PATH="${MPI_HOME}/bin:${PATH}"
    echo "MPI_HOME set to: ${MPI_HOME}"
fi

# DBCSR turns warnings into errors, and newer GCC versions warn about more of its code.
if [[ "${MLC_CP2K_COMPILER:-gcc}" == "gcc" ]]; then
    echo 'add_compile_options($<$<COMPILE_LANGUAGE:Fortran>:-w>)' > "${CUR}/no-warnings.cmake"
    sed -i "s#-DUSE_OPENMP=ON -DWITH_EXAMPLES=NO#& -DCMAKE_PROJECT_INCLUDE=${CUR}/no-warnings.cmake#" \
        "${TOOLCHAIN_DIR}/scripts/stage9/install_dbcsr.sh"
fi

# Under apptainer fakeroot, tar cannot restore archive owners.
export TAR_OPTIONS="--no-same-owner"
# Otherwise DBCSR takes its version from CP2K's git tag.
export GIT_CEILING_DIRECTORIES="${TOOLCHAIN_DIR}/build"

echo "Running CP2K toolchain installer..."
echo "  Args: ${TOOLCHAIN_ARGS}"
if ! ./install_cp2k_toolchain.sh ${TOOLCHAIN_ARGS}; then
    # The toolchain only prints the end of the log, which rarely has the error.
    FAILED_LOG="$(find build -name '*.log' -printf '%T@ %p\n' | sort -n | tail -1 | cut -d' ' -f2-)"
    echo "Errors in ${FAILED_LOG}:"
    grep -nE -B3 -A6 '(error|Error): |undefined reference|\*\*\* \[' "${FAILED_LOG}" | head -80 || true
    exit 1
fi

# For AOCC/LLVM: classic flang needs DBCSR internal .mod files (transitive module deps)
if [[ "${MLC_CP2K_COMPILER}" == "aocc" || "${MLC_CP2K_COMPILER}" == "llvm" ]]; then
    DBCSR_BUILD_DIR="$(ls -d "${TOOLCHAIN_DIR}"/build/dbcsr-*/build-cpu/src | head -1)"
    DBCSR_INSTALL_INC="$(ls -d "${TOOLCHAIN_DIR}"/install/dbcsr-*/include | head -1)"
    if [ -d "${DBCSR_BUILD_DIR}" ] && [ -d "${DBCSR_INSTALL_INC}" ]; then
        echo "Copying DBCSR internal .mod files for classic flang compatibility..."
        cp -n "${DBCSR_BUILD_DIR}"/*.mod "${DBCSR_INSTALL_INC}/" 2>/dev/null || true
    fi
fi

# Source the setup script to configure the environment for the CP2K build
source "${TOOLCHAIN_DIR}/install/setup"

# Re-export our compiler settings (the toolchain setup script overrides CC/CXX/FC)
export CC="${MLC_CP2K_CC}"
export CXX="${MLC_CP2K_CXX}"
export FC="${MLC_CP2K_FC}"
echo "Compiler after toolchain setup (re-exported):"
echo "  CC:  ${CC}"
echo "  CXX: ${CXX}"
echo "  FC:  ${FC}"

# Build CP2K with CMake
cd "$(realpath "${MLC_CP2K_SRC_PATH}")"
mkdir -p build
cd build

# Build cmake options based on compiler
CMAKE_EXTRA_OPTS=()
if [[ "${MLC_CP2K_COMPILER}" == "aocc" || "${MLC_CP2K_COMPILER}" == "llvm" ]]; then
    CMAKE_EXTRA_OPTS=(-DCP2K_USE_ELPA=OFF -DCP2K_USE_COSMA=OFF -DCP2K_USE_SIRIUS=OFF)
    # CP2K tunes for the build machine only with GNU and Intel compilers; flag-set flags come later and win.
    NATIVE_FLAGS="-O3 -march=native"
    export CFLAGS="${NATIVE_FLAGS} ${CFLAGS}" CXXFLAGS="${NATIVE_FLAGS} ${CXXFLAGS}"
    # Classic flang needs explicit free-form flag; CP2K cmake doesn't recognize it. CMake adds no -fPIC for LLVM's flang.
    CP2K_FFLAGS="${NATIVE_FLAGS} ${FFLAGS} -ffree-form -fPIC"
    # LLVM's flang rejects the default initialisers that this CP2K switch leaves out.
    if [[ "${MLC_CP2K_COMPILER}" == "llvm" ]]; then CP2K_FFLAGS="${CP2K_FFLAGS} -DFTN_NO_DEFAULT_INIT"; fi
    CMAKE_EXTRA_OPTS+=("-DCMAKE_Fortran_FLAGS=${CP2K_FFLAGS}")
fi

echo "Configuring CP2K with CMake..."
cmake .. \
    -DCMAKE_INSTALL_PREFIX=${INSTALL_DIR} \
    -DCMAKE_C_COMPILER=${MLC_CP2K_CC} \
    -DCMAKE_CXX_COMPILER=${MLC_CP2K_CXX} \
    -DCMAKE_Fortran_COMPILER=${MLC_CP2K_FC} \
    -DCP2K_USE_FFTW3=ON \
    -DCP2K_USE_LIBINT2=ON \
    -DCP2K_USE_LIBXC=ON \
    -DCP2K_USE_LIBXSMM=ON \
    -DCP2K_USE_MPI=ON \
    "${CMAKE_EXTRA_OPTS[@]}"

# Only cp2k itself is benchmarked; linking the unit tests with LTO crashes GCC 13.
echo "Building CP2K with ${CORES} cores..."
cmake --build . --target cp2k-bin -j${CORES}

echo "Installing CP2K..."
mkdir -p "${INSTALL_DIR}/bin" "${INSTALL_DIR}/lib" "${INSTALL_DIR}/share/cp2k"
cp bin/cp2k.psmp "${INSTALL_DIR}/bin/"
find . -name 'libcp2k.so*' -exec cp -P {} "${INSTALL_DIR}/lib/" \;
cp -r ../data "${INSTALL_DIR}/share/cp2k/"

echo "CP2K built successfully with ${MLC_CP2K_COMPILER:-gcc} compiler."
