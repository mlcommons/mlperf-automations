@echo off
setlocal enabledelayedexpansion

set "CUR_DIR=%CD%"
set "BUILD_DIR=%MLC_LLVM_BUILD_DIR%"
if "%BUILD_DIR%"=="" set "BUILD_DIR=%CUR_DIR%\build"

echo INSTALL_DIR=%MLC_LLVM_INSTALLED_PATH%
if exist "%MLC_LLVM_INSTALLED_PATH%" rmdir /s /q "%MLC_LLVM_INSTALLED_PATH%"
if "%MLC_CLEAN_BUILD%"=="yes" if exist "%BUILD_DIR%" rmdir /s /q "%BUILD_DIR%"
if not exist "%BUILD_DIR%" mkdir "%BUILD_DIR%"

cd /d "%BUILD_DIR%"
if errorlevel 1 exit /b 1

echo ******************************************************
echo !MLC_LLVM_CMAKE_CMD!
%MLC_LLVM_CMAKE_CMD%
if errorlevel 1 exit /b 1

rem Default jobs: min(logical CPUs, free memory / 4 GB)
set "NINJA_JOBS=%MLC_LLVM_BUILD_JOBS%"
if "%NINJA_JOBS%"=="" for /f %%j in ('powershell -NoProfile -Command "[Math]::Max(1, [Math]::Min([Environment]::ProcessorCount, [Math]::Floor((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 4MB)))"') do set "NINJA_JOBS=%%j"
echo [install-llvm-src] Using ninja -j%NINJA_JOBS%

rem cmake --build runs the ninja that CMake was configured with
set "TARGET_OPT="
if not "%MLC_LLVM_CHECK_ALL%"=="" set "TARGET_OPT=--target %MLC_LLVM_CHECK_ALL%"
"%MLC_CMAKE_BIN_WITH_PATH%" --build . -j %NINJA_JOBS% %TARGET_OPT%
if errorlevel 1 exit /b 1

"%MLC_CMAKE_BIN_WITH_PATH%" --build . -j %NINJA_JOBS% --target install
if errorlevel 1 exit /b 1

cd /d "%CUR_DIR%"
rmdir /s /q "%BUILD_DIR%"

echo ******************************************************
echo LLVM is built and installed to %MLC_LLVM_INSTALLED_PATH% ...
exit /b 0
