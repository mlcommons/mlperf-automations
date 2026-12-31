#!/bin/bash
set -e

TARBALL="binutils-${MLC_GNU_AS_VERSION}.tar.xz"
wget -nv -O "${TARBALL}" "https://ftp.gnu.org/gnu/binutils/${TARBALL}"
echo "${MLC_GNU_AS_SHA256}  ${TARBALL}" | sha256sum -c -
rm -rf src build
mkdir src build
tar xf "${TARBALL}" -C src --strip-components=1 --no-same-owner

# Built with the system compiler: the compiler under test may be the one that needs this assembler.
unset CFLAGS CXXFLAGS LDFLAGS AR RANLIB NM
cd build
../src/configure --prefix="${MLC_GNU_AS_INSTALL_PATH}" CC=/usr/bin/gcc CXX=/usr/bin/g++ \
  --disable-nls --disable-werror --disable-gdb --disable-gprofng --disable-ld --disable-shared
make -j"${MLC_HOST_CPU_TOTAL_PHYSICAL_CORES:-$(nproc)}" MAKEINFO=true all-gas
make MAKEINFO=true install-gas
"${MLC_GNU_AS_INSTALL_PATH}/bin/as" --version | head -1
