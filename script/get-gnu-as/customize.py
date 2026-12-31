from mlc import utils
import os


def preprocess(i):
    if i['os_info']['platform'] == 'windows':
        return {'return': 1, 'error': 'get-gnu-as supports Linux only'}
    i['env']['MLC_GNU_AS_INSTALL_PATH'] = os.path.join(os.getcwd(), 'install')
    return {'return': 0}


def postprocess(i):
    env = i['env']
    bin_dir = os.path.join(env['MLC_GNU_AS_INSTALL_PATH'], 'bin')
    if not os.path.isfile(os.path.join(bin_dir, 'as')):
        return {'return': 1, 'error': f'GNU as not found in {bin_dir}'}
    # GCC looks up "as" on PATH.
    env['+PATH'] = [bin_dir]
    return {'return': 0, 'version': env['MLC_GNU_AS_VERSION']}
