@echo off
setlocal
set "bench=%~dp0.."
set "PYTHONPATH=%bench%\obj\weight043\packages;%bench%\obj\kit-build\WeightLab\runtime\packages;%bench%;%bench%\obj\arrow"
set "HF_HUB_OFFLINE=1"
set "HF_HOME=%bench%\obj\weight043\hf"
set "HF_HUB_DISABLE_TELEMETRY=1"
set "OPENBLAS_NUM_THREADS=1"
set "OMP_NUM_THREADS=1"
if not defined TT_FULL_RUN set "TT_FULL_RUN=5ada28537ee982"
if "%~2"=="" goto help
if not "%~3"=="" goto help
python -B -u -X utf8 "%~dp0compare.py" "%TT_FULL_RUN%" "%~f1" "%~f2"
set "result=%ERRORLEVEL%"
goto finish
:help
echo Drop two WAV or FLAC files onto COMPARE.cmd or run it with their two paths.
echo This private 0.4.3 research experiment requires the training files on this PC.
set "result=2"
:finish
if not defined TT_UNATTENDED pause
exit /b %result%
