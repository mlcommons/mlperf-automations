from mlc import utils
import os


def preprocess(i):
    if i['os_info']['platform'] == 'windows':
        return {'return': 1, 'error': 'Windows is not supported for RELION builds'}
    return {'return': 0}


def postprocess(i):
    env = i['env']
    base = env.get('MLC_RELION_SRC_PATH', '') or os.getcwd()
    compiler_tag = env.get('MLC_COMPILER_FAMILY', '') or 'default'
    install_dir = os.path.join(base, 'install-{compiler}'.format(compiler=compiler_tag))
    bin_dir = os.path.join(install_dir, 'bin')
    if not os.path.isfile(os.path.join(bin_dir, 'relion_refine_mpi')):
        return {'return': 1, 'error': f'RELION binary (relion_refine_mpi) not found in {bin_dir}'}
    env['MLC_RELION_SRC_PATH'] = base
    env['MLC_RELION_INSTALL_PATH'] = install_dir
    env['MLC_RELION_BIN_PATH'] = bin_dir
    env['+PATH'] = [bin_dir]
    lib_dir = os.path.join(install_dir, 'lib')
    if os.path.isdir(lib_dir):
        env['+LD_LIBRARY_PATH'] = [lib_dir]
    return {'return': 0}
