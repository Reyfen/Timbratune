@echo off
setlocal
if "%~1"=="" goto help
if not "%~3"=="" goto help
if "%~2"=="" (
  python -B -u -X utf8 "%~dp0check46.py" "%~f1"
) else (
  python -B -u -X utf8 "%~dp0check46.py" "%~f1" "%~f2"
)
set "result=%ERRORLEVEL%"
goto finish
:help
echo Drop one or two local WAV or FLAC recordings on CHECK46.cmd.
echo The prepared research files on this PC are required.
set "result=2"
:finish
if not defined TT_UNATTENDED pause
exit /b %result%
