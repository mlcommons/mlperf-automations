#!/bin/bash
set -e

if [ ! -f "${MLC_DOWNLOAD_DOWNLOADED_PATH}" ]; then
  echo "Open MPI source tarball not found: ${MLC_DOWNLOAD_DOWNLOADED_PATH}"
  exit 1
fi

if [ -n "${MLC_OPENMPI_SLURM_PARTITION}" ]; then
  if ! command -v srun > /dev/null; then
    echo "slurm_partition=${MLC_OPENMPI_SLURM_PARTITION} given but srun is not available"
    exit 1
  fi
  srun --partition="${MLC_OPENMPI_SLURM_PARTITION}" --nodes=1 --ntasks=1 \
    --cpus-per-task="${MLC_OPENMPI_SLURM_CPUS}" --time="${MLC_OPENMPI_SLURM_TIME}" \
    --job-name=get-openmpi bash "${MLC_TMP_CURRENT_SCRIPT_PATH}/build.sh"
else
  bash "${MLC_TMP_CURRENT_SCRIPT_PATH}/build.sh"
fi
