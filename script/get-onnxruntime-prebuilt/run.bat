if exist install rmdir /S /Q install
if exist pkg rmdir /S /Q pkg
if exist %FILENAME% del /Q %FILENAME%

wget --no-check-certificate -O %FILENAME% "%URL%"
IF %ERRORLEVEL% NEQ 0 EXIT %ERRORLEVEL%

unzip -q %FILENAME% -d pkg
IF %ERRORLEVEL% NEQ 0 EXIT %ERRORLEVEL%

set INC=pkg\build\native\include
if exist pkg\buildTransitive\native\include set INC=pkg\buildTransitive\native\include
xcopy /E /I /Y %INC% install\%FOLDER%\include
IF %ERRORLEVEL% NEQ 0 EXIT %ERRORLEVEL%
xcopy /E /I /Y pkg\runtimes\%MLC_ONNXRUNTIME_RID%\native install\%FOLDER%\lib
IF %ERRORLEVEL% NEQ 0 EXIT %ERRORLEVEL%
rmdir /S /Q pkg

echo MLC_TMP_INSTALL_FOLDER=%FOLDER% > tmp-run-env.out
