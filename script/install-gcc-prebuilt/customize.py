from utils import *
import json
import os
import re
import shutil
import urllib.request
import zipfile


def _winlibs_release(version):
    """WinLibs x86_64 UCRT POSIX-threads build (gcc, g++, gfortran) for `version`, or the newest one."""
    url = 'https://api.github.com/repos/brechtsanders/winlibs_mingw/releases?per_page=30'
    try:
        req = urllib.request.Request(url, headers={'Accept': 'application/vnd.github+json'})
        with urllib.request.urlopen(req, timeout=60) as resp:
            releases = json.load(resp)
    except Exception as e:
        return {'return': 1, 'error': f'Cannot list WinLibs releases from {url}: {e}'}
    for rel in releases:
        if rel.get('prerelease') or rel.get('draft'):
            continue
        for asset in rel.get('assets', []):
            m = re.fullmatch(r'winlibs-x86_64-posix-seh-gcc-(\d+\.\d+\.\d+)-mingw-w64ucrt-[\d.]+-r\d+\.zip',
                             asset.get('name', ''))
            if m and version in ('', m.group(1)):
                return {'return': 0, 'version': m.group(1), 'url': asset['browser_download_url']}
    return {'return': 1, 'error': f"No WinLibs release found for GCC {version or 'latest'}"}


def preprocess(i):
    os_info = i['os_info']
    env = i['env']
    logger = i['automation'].logger

    if os_info['platform'] != 'windows':
        return {'return': 1, 'error': 'install-gcc-prebuilt currently supports Windows (WinLibs) only; use install-gcc-src elsewhere'}

    version = '' if is_true(env.get('MLC_GCC_PREBUILT_LATEST')) else env.get('MLC_VERSION', '')
    r = _winlibs_release(version)
    if r['return'] > 0:
        return r
    env['MLC_VERSION'] = r['version']
    logger.info(f"Downloading GCC {r['version']} from {r['url']} ...")

    r = download_file({'url': r['url']})
    if r['return'] > 0:
        return r
    archive = r['filename']
    with zipfile.ZipFile(archive) as z:
        z.extractall(os.getcwd())
    os.remove(archive)
    # The archive has a single mingw64/ top-level directory.
    top = os.path.join(os.getcwd(), 'mingw64')
    for name in os.listdir(top):
        shutil.move(os.path.join(top, name), os.getcwd())
    os.rmdir(top)

    bin_dir = os.path.join(os.getcwd(), 'bin')
    env['MLC_GCC_BIN_WITH_PATH'] = os.path.join(bin_dir, 'gcc.exe')
    env['MLC_GCC_INSTALLED_PATH'] = bin_dir
    env['MLC_GET_DEPENDENT_CACHED_PATH'] = env['MLC_GCC_BIN_WITH_PATH']
    env['+PATH'] = [bin_dir]
    return {'return': 0}


def postprocess(i):
    return {'return': 0, 'version': i['env']['MLC_VERSION']}
