#!/bin/bash
set -e
if [[ -z "${MLC_FSI_QUANTLIB_SRC_PATH}" ]]; then
    echo "AMD FSI QuantLib benchmark is not publicly available and cannot be downloaded automatically."
    echo "Provide a prebuilt tree containing fsi-qlbench with: --src=/path/to/fsi-quantlib"
    echo "It is an AMD-internal benchmark built on QuantLib."
    exit 1
fi
echo "Using user-provided AMD FSI QuantLib benchmark tree at: ${MLC_FSI_QUANTLIB_SRC_PATH}"
