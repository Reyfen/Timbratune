@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist "runtime\python.exe" (
    echo Extract the entire ZIP to a writable folder first.
    if not defined TT_UNATTENDED pause
    popd
    exit /b 2
)
"runtime\python.exe" -B -u -X utf8 "app\main.py" start remote --cpu
set "status=%ERRORLEVEL%"
if not "%status%"=="0" echo Failed. Check results\training.log or see the error above.
if not defined TT_UNATTENDED pause
popd
exit /b %status%
