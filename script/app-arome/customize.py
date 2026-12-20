from mlc import utils
import os


def preprocess(i):
    if i['os_info']['platform'] == 'windows':
        return {'return': 1, 'error': 'Windows is not supported for AROME (Meteo-France)'}
    return {'return': 0}


def postprocess(i):
    env = i['env']
    base = env.get('MLC_AROME_SRC_PATH', '')
    for rel in ['bin', '.']:
        bin_dir = os.path.join(base, rel)
        if os.path.isfile(os.path.join(bin_dir, 'MASTERODB')):
            break
    else:
        return {'return': 1, 'error': f'MASTERODB not found under {base} (looked in bin, .)'}
    env['MLC_AROME_INSTALL_PATH'] = base
    env['MLC_AROME_BIN_PATH'] = bin_dir
    env['+PATH'] = [bin_dir]
    lib_dir = os.path.join(base, 'lib')
    if os.path.isdir(lib_dir):
        env['+LD_LIBRARY_PATH'] = [lib_dir]
    return {'return': 0}
