from mlc import utils
import os


def preprocess(i):
    if i['os_info']['platform'] == 'windows':
        return {'return': 1, 'error': 'get-hdf5 supports Linux only'}
    i['env']['MLC_HDF5_INSTALL_PATH'] = os.path.join(os.getcwd(), 'install')
    return {'return': 0}


def postprocess(i):
    env = i['env']
    prefix = env['MLC_HDF5_INSTALL_PATH']
    if not os.path.isfile(os.path.join(prefix, 'include', 'hdf5.mod')):
        return {'return': 1, 'error': f'HDF5 Fortran modules not found in {prefix}/include'}
    env['HDF5_ROOT'] = prefix
    env['+PATH'] = [os.path.join(prefix, 'bin')]
    return {'return': 0, 'version': env['MLC_HDF5_VERSION']}
