from mlc import utils
import os


def preprocess(i):
    if i['os_info']['platform'] == 'windows':
        return {'return': 1, 'error': 'Windows is not supported for HPCG builds'}
    return {'return': 0}


def postprocess(i):
    env = i['env']
    base = env.get('MLC_HPCG_SRC_PATH', '') or os.getcwd()
    compiler_tag = env.get('MLC_COMPILER_FAMILY', '') or 'default'
    install_dir = os.path.join(base, 'install-{compiler}'.format(compiler=compiler_tag))
    bin_dir = os.path.join(install_dir, 'bin')
    if not os.path.isfile(os.path.join(bin_dir, 'xhpcg')):
        return {'return': 1, 'error': f'HPCG binary (xhpcg) not found in {bin_dir}'}
    env['MLC_HPCG_SRC_PATH'] = base
    env['MLC_HPCG_INSTALL_PATH'] = install_dir
    env['MLC_HPCG_BIN_PATH'] = bin_dir
    env['+PATH'] = [bin_dir]
    lib_dir = os.path.join(install_dir, 'lib')
    if os.path.isdir(lib_dir):
        env['+LD_LIBRARY_PATH'] = [lib_dir]
    return {'return': 0}
