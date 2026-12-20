#!/bin/bash
set -e
TAG="${MLC_COMPILER_FAMILY:-default}"
INSTALL="${PWD}/install-${TAG}"
[[ -f stream.c ]] || wget -nv https://www.cs.virginia.edu/stream/FTP/Code/stream.c
mkdir -p "${INSTALL}/bin"
# Kaveri build: stream_type=double stream_array_size=430080000 ntimes=100 +openmp.
${CC:-gcc} -O3 -march=native -fopenmp -mcmodel=medium \
    -DSTREAM_TYPE=double -DSTREAM_ARRAY_SIZE="${MLC_STREAM_ARRAY_SIZE:-430080000}" -DNTIMES="${MLC_STREAM_NTIMES:-100}" \
    stream.c -o "${INSTALL}/bin/stream_c.exe"
echo "STREAM built successfully."
