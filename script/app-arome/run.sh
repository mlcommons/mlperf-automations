#!/bin/bash
set -e
if [[ -z "${MLC_AROME_SRC_PATH}" ]]; then
    echo "AROME (Meteo-France) is not publicly available and cannot be downloaded automatically."
    echo "Provide a prebuilt tree containing MASTERODB with: --src=/path/to/arome"
    exit 1
fi
echo "Using user-provided AROME (Meteo-France) tree at: ${MLC_AROME_SRC_PATH}"
