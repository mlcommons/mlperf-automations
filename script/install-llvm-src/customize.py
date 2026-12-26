from mlc import utils
from utils import is_true
import platform
import os
import shutil


def preprocess(i):

    os_info = i['os_info']
    is_windows = os_info['platform'] == 'windows'

    env = i['env']

    q = '"' if is_windows else "'"

    clang_file_name = "clang.exe" if is_windows else "clang"

    if env.get('+MLC_LLVM_CMAKE_OPTIONS', '') != '':
        cmake_options = " ".join(env['+MLC_LLVM_CMAKE_OPTIONS'])
    else:
        cmake_options = ''

    if not is_true(env.get('MLC_LLVM_PER_TARGET_RUNTIME_DIR')):
        cmake_options += " -DLLVM_ENABLE_PER_TARGET_RUNTIME_DIR=OFF "

    extra_cmake_options = cmake_options + \
        env.get(
            'MLC_LLVM_EXTRA_CMAKE_OPTIONS',
            '').replace(
            '@@@',
            ' ').replace(
            '###',
            ';')

    if env.get('MLC_LLVM_INSTALLED_PATH', '') != '' and os.path.exists(
            env.get('MLC_LLVM_INSTALLED_PATH')):
        install_prefix = env['MLC_LLVM_INSTALLED_PATH']
    else:
        install_prefix = os.path.join(os.getcwd(), "install")

    if is_true(env.get('MLC_CLEAN')):
        env['MLC_CLEAN_BUILD'] = 'yes'

    if os.path.exists(os.path.join(install_prefix, "bin", clang_file_name)) and is_true(
            env.get('MLC_LLVM_USE_INSTALLED_DIR')):
        i['run_script_input']['script_name'] = "no-install"  # skip install
    else:
        if env.get('MLC_LLVM_CONDA_ENV', '') == "yes":
            install_prefix = env['MLC_CONDA_PREFIX']
            extra_cmake_options = f"-DCMAKE_SHARED_LINKER_FLAGS=-L{install_prefix} -Wl,-rpath,{install_prefix}"

        if is_true(env.get('MLC_LLVM_16_INTEL_MLPERF_INFERENCE', '')):
            env['MLC_REQUIRE_INSTALL'] = 'yes'
            i['run_script_input']['script_name'] = "install-llvm-16-intel-mlperf-inference"
            clang_file_name = "llvm-link"
            # env['USE_LLVM'] = install_prefix
            # env['LLVM_DIR'] = os.path.join(env['USE_LLVM'], "lib", "cmake", "llvm")
        else:
            if env.get('+MLC_LLVM_ENABLE_RUNTIMES', '') != '':
                enable_runtimes = ";".join(env['+MLC_LLVM_ENABLE_RUNTIMES'])
            else:
                enable_runtimes = ''

            if env.get('+MLC_LLVM_ENABLE_PROJECTS', '') != '':
                enable_projects = ";".join(env['+MLC_LLVM_ENABLE_PROJECTS'])
            else:
                enable_projects = ''

            llvm_build_type = env['MLC_LLVM_BUILD_TYPE']

            targets_to_build = env.get('MLC_LLVM_TARGETS_TO_BUILD')
            host_platform = env.get('MLC_HOST_PLATFORM_FLAVOR', '')
            if not targets_to_build:
                if 'arm64' in host_platform or 'aarch64' in host_platform:
                    targets_to_build = 'AArch64'
                else:
                    targets_to_build = 'X86'

            cross_compile_options = env.get('MLC_LLVM_CROSS_COMPILE_FLAGS', '')
            target_triple = env.get('MLC_LLVM_TARGET_TRIPLE', '')
            compiler_rt_target_triple_string = ""

            if target_triple != '':
                target_triple_string = f""" -DLLVM_DEFAULT_TARGET_TRIPLE="{target_triple}" """
                compiler_rt_target_triple_string = f""" -DCOMPILER_RT_DEFAULT_TARGET_TRIPLE="{target_triple}" """
            elif is_true(env.get('MLC_LLVM_FLANG_NEEDS_TARGET_TRIPLE')) and ('flang' in enable_projects or 'flang' in enable_runtimes):
                # Auto-detect target triple when building with flang or runtimes
                # (needed for compiler-rt to find the correct builtins arch)
                target_triple = get_target_triple()
                target_triple_string = f""" -DLLVM_DEFAULT_TARGET_TRIPLE="{target_triple}" """
                compiler_rt_target_triple_string = f""" -DCOMPILER_RT_DEFAULT_TARGET_TRIPLE="{target_triple}" """
            else:
                target_triple_string = ""
                compiler_rt_target_triple_string = ""

            # Auto-select linker: prefer lld > gold > default
            if not is_windows and '-DLLVM_USE_LINKER=' not in extra_cmake_options:
                linker = detect_linker()
                if linker:
                    extra_cmake_options += f" -DLLVM_USE_LINKER={linker}"

            cmake_bin = "cmake"
            src_dir = os.path.join(env["MLC_LLVM_SRC_REPO_PATH"], "llvm")
            cmake_install_prefix = install_prefix
            if is_windows:
                # Full paths: vcvars64.bat puts other tools ahead of the detected ones in PATH
                cmake_bin = f'"{env["MLC_CMAKE_BIN_WITH_PATH"]}"'
                # CMake treats backslashes in cache values as escapes
                src_dir = src_dir.replace('\\', '/')
                cmake_install_prefix = install_prefix.replace('\\', '/')
                if '-DCMAKE_C_COMPILER=' not in extra_cmake_options:
                    cl = env['MLC_CL_BIN_WITH_PATH'].replace('\\', '/')
                    extra_cmake_options += f' -DCMAKE_C_COMPILER="{cl}" -DCMAKE_CXX_COMPILER="{cl}"'

            cmake_cmd = f"""{cmake_bin} {src_dir} -GNinja -DCMAKE_BUILD_TYPE={llvm_build_type} -DLLVM_ENABLE_PROJECTS={q}{enable_projects}{q} -DLLVM_ENABLE_RUNTIMES={q}{enable_runtimes}{q} -DCMAKE_INSTALL_PREFIX={q}{cmake_install_prefix}{q} -DLLVM_ENABLE_RTTI=ON -DLLVM_ENABLE_EH={'OFF' if 'flang' in enable_projects else 'ON'} -DLLVM_INSTALL_UTILS=ON -DLLVM_TARGETS_TO_BUILD={targets_to_build} {cross_compile_options} {target_triple_string} {compiler_rt_target_triple_string} {extra_cmake_options}"""

            # Append custom C/CXX flags if specified via _custom-flags.#
            # variation
            custom_flags = env.get('MLC_LLVM_CUSTOM_FLAGS', '').strip()
            if custom_flags:
                cmake_cmd += f' -DCMAKE_C_FLAGS={q}{custom_flags}{q}'
                cmake_cmd += f' -DCMAKE_CXX_FLAGS={q}{custom_flags}{q}'

            env['MLC_LLVM_CMAKE_CMD'] = cmake_cmd

    need_version = env.get('MLC_VERSION', '')

    # print(cmake_cmd)

    env['MLC_LLVM_INSTALLED_PATH'] = install_prefix
    env['MLC_LLVM_CLANG_BIN_WITH_PATH'] = os.path.join(
        env['MLC_LLVM_INSTALLED_PATH'], "bin", clang_file_name)

    # env['+PATH'] = []
    return {'return': 0}


def get_target_triple():
    machine = platform.machine()       # e.g. 'arm64' or 'x86_64'
    system = platform.system().lower()  # e.g. 'darwin', 'linux'
    release = platform.release()       # e.g. '24.6.0'

    if system == "darwin":
        # Darwin = macOS, append apple-darwin
        return f"{machine}-apple-darwin{release}"
    elif system == "linux":
        # Use gcc -dumpmachine to get the real system triple (e.g. aarch64-linux-gnu
        # vs aarch64-pc-linux-gnu) so the stage-2 clang finds C++ headers
        # correctly.
        import subprocess
        try:
            triple = subprocess.check_output(
                ["gcc", "-dumpmachine"], text=True).strip()
            if triple:
                return triple
        except (FileNotFoundError, subprocess.CalledProcessError):
            pass
        return f"{machine}-pc-linux-gnu"
    elif system == "windows":
        return f"{machine}-pc-windows-msvc"
    else:
        return f"{machine}-{system}-{release}"


def detect_linker():
    """Auto-detect the best available linker: lld > gold > None (default ld)."""
    for linker in ['lld', 'gold']:
        if shutil.which(linker) or shutil.which(f'ld.{linker}'):
            return linker
    return None


def postprocess(i):

    env = i['env']

    env['MLC_GET_DEPENDENT_CACHED_PATH'] = env['MLC_LLVM_CLANG_BIN_WITH_PATH']

    if env.get('MLC_LLVM_CONDA_ENV', '') != "yes":
        # We don't need to check default paths here because we force install to
        # cache
        env['+PATH'] = [os.path.join(env['MLC_LLVM_INSTALLED_PATH'], "bin")]

        path_include = os.path.join(env['MLC_LLVM_INSTALLED_PATH'], 'include')
        if os.path.isdir(path_include):
            env['+C_INCLUDE_PATH'] = [path_include]

    if env.get('MLC_GIT_REPO_CURRENT_HASH', '') != '':
        env['MLC_LLVM_SRC_REPO_COMMIT'] = env['MLC_GIT_REPO_CURRENT_HASH']

    return {'return': 0}
