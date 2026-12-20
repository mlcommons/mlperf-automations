from mlc import utils
import os


def preprocess(i):
    if i['os_info']['platform'] == 'windows':
        return {'return': 1, 'error': 'Windows is not supported for Met Office Unified Model (UM_N96_NWP)'}
    return {'return': 0}


def postprocess(i):
    env = i['env']
    base = env.get('MLC_UM_N96_NWP_SRC_PATH', '')
    for rel in ['bin', 'build/bin', '.']:
        bin_dir = os.path.join(base, rel)
        if os.path.isfile(os.path.join(bin_dir, 'um-atmos-nwp.exe')):
            break
    else:
        return {'return': 1, 'error': f'um-atmos-nwp.exe not found under {base} (looked in bin, build/bin, .)'}
    env['MLC_UM_N96_NWP_INSTALL_PATH'] = base
    env['MLC_UM_N96_NWP_BIN_PATH'] = bin_dir
    env['+PATH'] = [bin_dir]
    lib_dir = os.path.join(base, 'lib')
    if os.path.isdir(lib_dir):
        env['+LD_LIBRARY_PATH'] = [lib_dir]
    return {'return': 0}
