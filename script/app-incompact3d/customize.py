from mlc import utils
import os


def preprocess(i):
    if i['os_info']['platform'] == 'windows':
        return {'return': 1, 'error': 'Windows is not supported for Incompact3d builds'}
    return {'return': 0}


def postprocess(i):
    env = i['env']
    base = env.get('MLC_INCOMPACT3D_SRC_PATH', '') or os.getcwd()
    compiler_tag = env.get('MLC_COMPILER_FAMILY', '') or 'default'
    install_dir = os.path.join(base, 'build-{compiler}'.format(compiler=compiler_tag))
    bin_dir = os.path.join(install_dir, 'bin')
    if not os.path.isfile(os.path.join(bin_dir, 'xcompact3d')):
        return {'return': 1, 'error': f'Incompact3d binary (xcompact3d) not found in {bin_dir}'}
    env['MLC_INCOMPACT3D_SRC_PATH'] = base
    env['MLC_INCOMPACT3D_INSTALL_PATH'] = install_dir
    env['MLC_INCOMPACT3D_BIN_PATH'] = bin_dir
    env['+PATH'] = [bin_dir]
    env['MLC_INCOMPACT3D_PY4_PATH'] = os.path.join(base, 'Py4Incompact3D')
    lib_dir = os.path.join(install_dir, 'lib')
    if os.path.isdir(lib_dir):
        env['+LD_LIBRARY_PATH'] = [lib_dir]
    return {'return': 0}
