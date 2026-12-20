from mlc import utils
import os


def preprocess(i):
    if i['os_info']['platform'] == 'windows':
        return {'return': 1, 'error': 'Windows is not supported for HeFFTe builds'}
    return {'return': 0}


def postprocess(i):
    env = i['env']
    base = env.get('MLC_HEFFTE_SRC_PATH', '') or os.getcwd()
    compiler_tag = env.get('MLC_COMPILER_FAMILY', '') or 'default'
    install_dir = os.path.join(base, 'build-{compiler}'.format(compiler=compiler_tag))
    bin_dir = os.path.join(install_dir, 'benchmarks')
    if not os.path.isfile(os.path.join(bin_dir, 'speed3d_r2c')):
        return {'return': 1, 'error': f'HeFFTe binary (speed3d_r2c) not found in {bin_dir}'}
    env['MLC_HEFFTE_SRC_PATH'] = base
    env['MLC_HEFFTE_INSTALL_PATH'] = install_dir
    env['MLC_HEFFTE_BIN_PATH'] = bin_dir
    env['+PATH'] = [bin_dir]
    lib_dir = os.path.join(install_dir, 'lib')
    if os.path.isdir(lib_dir):
        env['+LD_LIBRARY_PATH'] = [lib_dir]
    return {'return': 0}
