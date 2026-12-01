from mlc import utils
import os


def preprocess(i):
    os_info = i['os_info']
    env = i['env']

    logger = i['automation'].logger

    machine = env.get('MLC_HOST_OS_MACHINE', '')
    if machine in ['', 'x86_64', 'amd64', 'AMD64']:
        arch = 'x64'
    elif machine in ['aarch64', 'arm64']:
        arch = 'arm64'
    else:
        return {'return': 1,
                'error': f'Unsupported host machine for onnxruntime prebuilt: {machine}'}

    hostos = env['MLC_HOST_OS_TYPE']
    if hostos == 'darwin':
        hostos = 'osx'
    elif hostos == 'windows':
        hostos = 'win'

    package = 'Microsoft.ML.OnnxRuntime'
    device = env.get('MLC_ONNXRUNTIME_DEVICE', '')
    if device == 'gpu':
        if hostos == 'osx':
            return {'return': 1,
                    'error': 'onnxruntime GPU prebuilt is not available for macOS'}
        package += '.Gpu.Linux' if hostos == 'linux' else '.Gpu.Windows'

    version = env['MLC_VERSION']

    FOLDER = 'onnxruntime-{}-{}{}-{}'.format(
        hostos, arch, '-gpu' if device == 'gpu' else '', version)

    FILENAME = FOLDER + '.nupkg'

    # GitHub release assets for microsoft/onnxruntime are no longer reachable
    URL = 'https://www.nuget.org/api/v2/package/{}/{}'.format(package, version)

    logger.info('')
    logger.info('Downloading from {}'.format(URL))
    logger.info('')

    env['FOLDER'] = FOLDER
    env['FILENAME'] = FILENAME
    env['URL'] = URL
    env['MLC_ONNXRUNTIME_RID'] = '{}-{}'.format(hostos, arch)

    return {'return': 0}


def postprocess(i):

    env = i['env']

    hostos = env['MLC_HOST_OS_TYPE']

    install_folder = env['MLC_TMP_INSTALL_FOLDER']

    for key in ['+C_INCLUDE_PATH', '+CPLUS_INCLUDE_PATH',
                '+LD_LIBRARY_PATH', '+DYLD_FALLBACK_LIBRARY_PATH']:
        #        20221024: we save and restore env in the main script and can clean env here for determinism
        #        if key not in env:
        env[key] = []

    include_path = os.path.join(
        os.getcwd(),
        'install',
        install_folder,
        'include')

    env['+C_INCLUDE_PATH'].append(include_path)
    env['+CPLUS_INCLUDE_PATH'].append(include_path)

    lib_path = os.path.join(os.getcwd(), 'install', install_folder, 'lib')

    env['+LD_LIBRARY_PATH'].append(lib_path)
    env['+DYLD_FALLBACK_LIBRARY_PATH'].append(lib_path)

    if hostos == 'windows':
        # For dynamic libraries
        env['+PATH'] = [lib_path]

    env['MLC_ONNXRUNTIME_LIB_PATH'] = lib_path
    env['MLC_ONNXRUNTIME_INCLUDE_PATH'] = include_path

    return {'return': 0}
