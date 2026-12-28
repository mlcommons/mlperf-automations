from mlc import utils
from utils import is_true
import os
import re
import subprocess

# AOCC: classic flang is the 'flang' driver; the new toolchain's aof is also installed as flang-new
# (configure/libtool only recognise that name; staging 'flang' is a clang link that defers to gfortran).
_COMPILERS = {
    'gcc': ('gcc', 'g++', 'gfortran'),
    'llvm': ('clang', 'clang++', 'flang'),
    'aocc': ('clang', 'clang++', 'flang'),
    'aocc-new': ('aoc', 'aoc++', 'flang-new'),
}


def _latest_version():
    out = subprocess.run(['git', 'ls-remote', '--tags', '--refs', 'https://github.com/open-mpi/ompi', 'v*'],
                         capture_output=True, text=True, timeout=120)
    versions = re.findall(r'refs/tags/v(\d+)\.(\d+)\.(\d+)$', out.stdout, re.M)
    if not versions:
        return ''
    return '.'.join(max(versions, key=lambda v: tuple(map(int, v))))


def preprocess(i):
    env = i['env']
    logger = i['automation'].logger

    if os.name == 'nt':
        return {'return': 1, 'error': 'get-openmpi supports Linux only'}

    version = env.get('MLC_VERSION', '').strip()
    if not version and is_true(env.get('MLC_OPENMPI_LATEST')):
        version = _latest_version()
        if not version:
            return {'return': 1, 'error': 'could not resolve the latest Open MPI release; pass _version.<x.y.z>'}
    if not re.match(r'^\d+\.\d+\.\d+$', version):
        return {'return': 1, 'error': f"invalid Open MPI version '{version}'"}
    env['MLC_OPENMPI_VERSION'] = version
    major_minor = '.'.join(version.split('.')[:2])
    env['MLC_OPENMPI_SRC_URL'] = (f"https://download.open-mpi.org/release/open-mpi/v{major_minor}/"
                                  f"openmpi-{version}.tar.bz2")

    compiler = env.get('MLC_OPENMPI_COMPILER', 'gcc')
    if compiler == 'aocc' and is_true(env.get('MLC_OPENMPI_AOCC_NEW_TOOLCHAIN')):
        compiler = 'aocc-new'
    cc, cxx, fc = _COMPILERS[compiler]
    bin_dir = ''
    if env.get('MLC_OPENMPI_COMPILER_PATH', ''):
        bin_dir = os.path.join(env['MLC_OPENMPI_COMPILER_PATH'], 'bin')
        if not os.path.isdir(bin_dir):
            return {'return': 1, 'error': f"compiler bin dir not found: {bin_dir}"}
    for key, exe in (('MLC_OPENMPI_CC', cc), ('MLC_OPENMPI_CXX', cxx), ('MLC_OPENMPI_FC', fc)):
        if not env.get(key, ''):
            env[key] = os.path.join(bin_dir, exe) if bin_dir else exe

    env['MLC_OPENMPI_INSTALL_PATH'] = os.path.join(os.getcwd(), 'install')
    logger.info(f"Open MPI {version} with CC={env['MLC_OPENMPI_CC']} FC={env['MLC_OPENMPI_FC']}")
    return {'return': 0}


def postprocess(i):
    env = i['env']
    prefix = env['MLC_OPENMPI_INSTALL_PATH']
    if not os.path.isfile(os.path.join(prefix, 'bin', 'mpirun')):
        return {'return': 1, 'error': f"Open MPI install not found in {prefix}"}
    env['MLC_OPENMPI_BIN_WITH_PATH'] = os.path.join(prefix, 'bin', 'mpirun')
    env['+PATH'] = [os.path.join(prefix, 'bin')]
    env['+LD_LIBRARY_PATH'] = [os.path.join(prefix, 'lib')]
    return {'return': 0, 'version': env['MLC_OPENMPI_VERSION']}
