from mlc import utils
import os
import glob


def preprocess(i):
    if i['os_info']['platform'] == 'windows':
        return {'return': 1, 'error': 'Windows is not supported for Nektar++ builds'}
    return {'return': 0}


def postprocess(i):
    env = i['env']
    src_path = env.get('MLC_NEKTAR_SRC_PATH', '')
    libs = glob.glob(os.path.join(src_path, 'build/library/LibUtilities/libLibUtilities.so*'))
    if not libs:
        return {'return': 1, 'error': f'Nektar++ artifact not found under {src_path}'}
    bin_dir = os.path.dirname(libs[0])
    dist = os.path.join(src_path, 'build', 'dist')
    env['MLC_NEKTAR_INSTALL_PATH'] = dist if os.path.isdir(os.path.join(dist, 'bin')) else os.path.join(src_path, 'build')
    if os.path.isdir(os.path.join(dist, 'bin')):
        bin_dir = os.path.join(dist, 'bin')
        env['+LD_LIBRARY_PATH'] = [os.path.join(dist, 'lib64'), os.path.join(dist, 'lib')]
    env['MLC_NEKTAR_BIN_PATH'] = bin_dir
    env['+PATH'] = [bin_dir]
    return {'return': 0}
