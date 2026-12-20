from mlc import utils
import os


def preprocess(i):
    if i['os_info']['platform'] == 'windows':
        return {'return': 1, 'error': 'Windows is not supported for STREAM builds'}
    return {'return': 0}


def postprocess(i):
    env = i['env']
    base = env.get('MLC_STREAM_SRC_PATH', '') or os.getcwd()
    compiler_tag = env.get('MLC_COMPILER_FAMILY', '') or 'default'
    install_dir = os.path.join(base, 'install-{compiler}'.format(compiler=compiler_tag))
    bin_dir = os.path.join(install_dir, 'bin')
    if not os.path.isfile(os.path.join(bin_dir, 'stream_c.exe')):
        return {'return': 1, 'error': f'STREAM binary (stream_c.exe) not found in {bin_dir}'}
    env['MLC_STREAM_SRC_PATH'] = base
    env['MLC_STREAM_INSTALL_PATH'] = install_dir
    env['MLC_STREAM_BIN_PATH'] = bin_dir
    env['+PATH'] = [bin_dir]
    lib_dir = os.path.join(install_dir, 'lib')
    if os.path.isdir(lib_dir):
        env['+LD_LIBRARY_PATH'] = [lib_dir]
    return {'return': 0}
