#!/bin/bash

set -e

if [[ -z "${MLC_OPENFOAM_SRC_PATH}" ]]; then
    echo "OpenFOAM source not found!"
    exit 1
fi

OPENFOAM_SRC="${MLC_OPENFOAM_SRC_PATH}"
CORES="${MLC_HOST_CPU_TOTAL_PHYSICAL_CORES:-$(nproc)}"

echo "Building OpenFOAM from: ${OPENFOAM_SRC}"

cd "${OPENFOAM_SRC}"

# Ensure standard system paths are available (needed by OpenFOAM's etc/bashrc)
export PATH="/usr/local/bin:/usr/bin:/bin:${PATH}"

# An empty entry means "." to the compiler and breaks OpenFOAM's -iquote order (wrong createFields.H).
for v in CPATH C_INCLUDE_PATH CPLUS_INCLUDE_PATH; do
    p=$(echo "${!v}" | sed -E 's/:+/:/g; s/^://; s/:$//')
    if [[ -n "$p" ]]; then export "$v=$p"; else unset "$v"; fi
done

if [[ -n "${MLC_COMPILER_BIN_DIR}" ]]; then
    case "${MLC_COMPILER_FAMILY}" in
        gcc) WM_COMPILER_NAME=Gcc ;;
        oneapi) WM_COMPILER_NAME=Icx ;;
        *) WM_COMPILER_NAME=Clang ;;
    esac
    # etc/bashrc reads prefs.sh, so the benchmark run uses the same compiler setting.
    echo "export WM_COMPILER=${WM_COMPILER_NAME}" > etc/prefs.sh
    # lld rejects the --add-needed that OpenFOAM passes by default.
    if [[ "${WM_COMPILER_NAME}" == "Clang" ]]; then echo 'export WM_COMPILE_CONTROL="+lld"' >> etc/prefs.sh; fi
    # -ffast-math lets the compiler compute unused values, which OpenFOAM's floating-point trap would abort on.
    case " ${CXXFLAGS} " in
        *-ffast-math*|*-Ofast*) echo 'export FOAM_SIGFPE=false' >> etc/prefs.sh ;;
    esac
    export PATH="${MLC_COMPILER_BIN_DIR}:${PATH}"
    # OpenFOAM joins objects with plain "ld -r", which cannot read Clang's -flto objects.
    if [[ "${WM_COMPILER_NAME}" == "Clang" && -x "${MLC_COMPILER_BIN_DIR}/ld.lld" ]]; then
        mkdir -p "${OPENFOAM_SRC}/build/ldbin"
        ln -sf "${MLC_COMPILER_BIN_DIR}/ld.lld" "${OPENFOAM_SRC}/build/ldbin/ld"
        export PATH="${OPENFOAM_SRC}/build/ldbin:${PATH}"
    fi
fi

# The default is a ThirdParty Scotch build that the source repository does not include.
bin/tools/foamConfigurePaths -scotch scotch-system

# Source the OpenFOAM environment
if [[ -f etc/bashrc ]]; then
    source etc/bashrc || true
else
    echo "OpenFOAM etc/bashrc not found!"
    exit 1
fi

# etc/bashrc clears these, so set them after it.
export FOAM_EXTRA_CFLAGS="${CFLAGS}" FOAM_EXTRA_CXXFLAGS="${CXXFLAGS}" FOAM_EXTRA_LDFLAGS="${LDFLAGS}"
# GCC otherwise runs each LTO link on one core (hours in total); the code is the same.
if [[ "${WM_COMPILER}" == "Gcc" && " ${LDFLAGS} " == *" -flto "* ]]; then FOAM_EXTRA_LDFLAGS="${LDFLAGS} -flto=16"; fi

case "${WM_COMPILER}" in
    Gcc) WM_CXX=g++ ;;
    Icx) WM_CXX=icpx ;;
    *) WM_CXX=clang++ ;;
esac
echo "OpenFOAM compiler: ${WM_OPTIONS} $(command -v ${WM_CXX}) $(${WM_CXX} --version | head -1)"
if [[ -n "${MLC_COMPILER_BIN_DIR}" && "$(command -v ${WM_CXX})" != "${MLC_COMPILER_BIN_DIR}/${WM_CXX}" ]]; then
    echo "OpenFOAM would not use the compiler from ${MLC_COMPILER_BIN_DIR}"
    exit 1
fi

# Build OpenFOAM
echo "Building OpenFOAM with ${CORES} cores..."
# No -q: queue mode breaks relative includes (coldEngineFoam picks up XiFoam/createFields.H) and links modules too early.
./Allwmake -j${CORES} -s 2>&1

echo "OpenFOAM built successfully."
