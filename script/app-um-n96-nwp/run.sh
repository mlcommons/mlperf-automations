#!/bin/bash
set -e
if [[ -z "${MLC_UM_N96_NWP_SRC_PATH}" ]]; then
    echo "Met Office Unified Model (UM_N96_NWP) is not publicly available and cannot be downloaded automatically."
    echo "Provide a prebuilt tree containing um-atmos-nwp.exe with: --src=/path/to/um-n96-nwp"
    echo "Source/input are supplied by the Met Office via AMD (see Kaveri datasets/um_n96_nwp)."
    exit 1
fi
echo "Using user-provided Met Office Unified Model (UM_N96_NWP) tree at: ${MLC_UM_N96_NWP_SRC_PATH}"
