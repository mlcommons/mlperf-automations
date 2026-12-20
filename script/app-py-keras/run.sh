#!/bin/bash
set -e
TAG="${MLC_COMPILER_FAMILY:-default}"
VENV="${PWD}/venv-${TAG}"
"${MLC_PYTHON_BIN_WITH_PATH:-python3}" -m venv "${VENV}"
"${VENV}/bin/python3" -m pip install --upgrade pip
# Kaveri used a ZenDNN TensorFlow 2.10 build; _zentf adds AMD's public ZenDNN TF plugin.
"${VENV}/bin/python3" -m pip install ${MLC_PY_KERAS_PIP_PKGS:-tensorflow-cpu} keras numpy pandas
"${VENV}/bin/python3" -c "import tensorflow as tf; print('TensorFlow', tf.__version__)"
