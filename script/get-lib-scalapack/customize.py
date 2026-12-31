from mlc import utils
import os


def preprocess(i):
    if i['os_info']['platform'] == 'windows':
        return {'return': 1, 'error': 'get-lib-scalapack supports Linux only'}
    i['env']['MLC_SCALAPACK_LIB_PATH'] = os.path.join(os.getcwd(), 'install', 'lib')
    return {'return': 0}


def postprocess(i):
    env = i['env']
    lib = os.path.join(env['MLC_SCALAPACK_LIB_PATH'], 'libscalapack.a')
    if not os.path.isfile(lib):
        return {'return': 1, 'error': f'{lib} not found'}
    return {'return': 0, 'version': env['MLC_SCALAPACK_VERSION']}
