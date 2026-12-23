#!/bin/bash

set -e

# Skip when user-provided library path is supplied (path.# variation)
if [[ "${MLC_JEMALLOC_LIB_PATH_PROVIDED}" == "yes" ]]; then
    echo "User-provided library path mode - skipping build"
    exit 0
fi

cd ${MLC_JEMALLOC_SRC_PATH}
autoconf
cd - 

mkdir -p obj
cd obj

# libjemalloc.so is a shared lib: benchmark flagsets' -no-pie/-fno-pie turn its link into an executable link.
for v in CFLAGS CXXFLAGS LDFLAGS; do
    [[ -n "${!v}" ]] && export "$v=$(echo " ${!v} " | sed -E 's/ -(f?no-pie)( |$)/ /g; s/^ +| +$//g')"
done

echo "${MLC_JEMALLOC_CONFIGURE_COMMAND}"
${MLC_JEMALLOC_CONFIGURE_COMMAND}

make
make install

rm -rf obj
