#!/bin/bash
set -e

SRC="${MLC_OPENMPI_SRC_PATH}/openmpi-${MLC_OPENMPI_VERSION}"
if [ ! -x "${SRC}/configure" ]; then
  echo "Open MPI source not found: ${SRC}"
  exit 1
fi

# Out-of-tree build on local disk keeps the cached source pristine for other compilers.
BUILD="$(mktemp -d "${TMPDIR:-/tmp}/openmpi-build.XXXXXX")"
trap 'rm -rf "${BUILD}"' EXIT
JOBS="${SLURM_CPUS_PER_TASK:-$(nproc)}"
echo "Building Open MPI ${MLC_OPENMPI_VERSION} on $(hostname) in ${BUILD} with ${JOBS} jobs"

CC="${MLC_OPENMPI_CC}"; CXX="${MLC_OPENMPI_CXX}"; FC="${MLC_OPENMPI_FC}"
SRC_COMPILER="${MLC_OPENMPI_COMPILER_PATH%/}"
LOCAL_COMPILER=""
# configure runs thousands of short compiles, which are much faster from a node-local compiler copy than from NFS.
if [[ -n "${SRC_COMPILER}" && "${MLC_OPENMPI_LOCAL_COMPILER_COPY,,}" =~ ^(1|true|yes|on)$ ]]; then
  LOCAL_COMPILER="${BUILD}/compiler"
  cp -r "${SRC_COMPILER}" "${LOCAL_COMPILER}"
  CC="${CC/#${SRC_COMPILER}/${LOCAL_COMPILER}}"
  CXX="${CXX/#${SRC_COMPILER}/${LOCAL_COMPILER}}"
  FC="${FC/#${SRC_COMPILER}/${LOCAL_COMPILER}}"
fi

CC_DIR="$(dirname "${CC}")"
if [ "${CC_DIR}" != "." ] && [ -d "${CC_DIR}/../lib" ]; then
  export LD_LIBRARY_PATH="${CC_DIR}/../lib:${LD_LIBRARY_PATH}"
fi

rm -rf "${MLC_OPENMPI_INSTALL_PATH}"
mkdir "${BUILD}/obj"
cd "${BUILD}/obj"
"${SRC}/configure" --prefix="${MLC_OPENMPI_INSTALL_PATH}" \
  CC="${CC}" CXX="${CXX}" FC="${FC}" \
  CFLAGS=-O2 CXXFLAGS=-O2 FCFLAGS=-O2 \
  ${MLC_OPENMPI_CONFIGURE_FLAGS} ${MLC_OPENMPI_EXTRA_CONFIGURE_FLAGS}
make -j"${JOBS}"
make install

if [ -n "${LOCAL_COMPILER}" ]; then
  # Point the wrapper data and other text files back at the original compiler.
  grep -rlI --null -F "${LOCAL_COMPILER}" "${MLC_OPENMPI_INSTALL_PATH}" \
    | xargs -0 -r sed -i "s|${LOCAL_COMPILER}|${SRC_COMPILER}|g"
  # Drop RUNPATH entries into the temporary copy (flang adds its lib dir); a dangling /tmp RUNPATH
  # would let anyone who recreates that path inject libraries. Users get the runtime via LD_LIBRARY_PATH.
  python3 - "${LOCAL_COMPILER}" "${MLC_OPENMPI_INSTALL_PATH}" <<'PY'
import os, re, sys
local, prefix = sys.argv[1].encode(), sys.argv[2]
entry = re.compile(rb':' + re.escape(local) + rb'[^\x00:]*')
for root, _, files in os.walk(prefix):
    for name in files:
        path = os.path.join(root, name)
        if os.path.islink(path):
            continue
        with open(path, 'rb') as f:
            data = f.read()
        if not data.startswith(b'\x7fELF') or local not in data:
            continue
        # Same-length NUL padding keeps the string table layout intact.
        new = entry.sub(lambda m: b'\x00' * len(m.group(0)), data)
        if new != data:
            with open(path, 'wb') as f:
                f.write(new)
PY
  for f in $(grep -rl -F "${LOCAL_COMPILER}" "${MLC_OPENMPI_INSTALL_PATH}" 2>/dev/null); do
    if readelf -d "$f" 2>/dev/null | grep -q -F "${LOCAL_COMPILER}"; then
      echo "ERROR: ${f} has a RUNPATH into the temporary compiler copy"
      exit 1
    fi
  done
fi
