@echo off
setlocal
cd /d "%~dp0..\..\.."
set "TIMBRATUNE_DATA_DIR=%CD%\tools\weight-bench\obj\main049\demo-data"
set "TIMBRATUNE_FAKE_MIC=%CD%\tools\weight-bench\obj\main049\check.wav"
if not exist "%TIMBRATUNE_FAKE_MIC%" python tools\weight-bench\check049\fixture.py
if not exist "%TIMBRATUNE_FAKE_MIC%" exit /b 1
start "" "publish\Timbratune-0.4.9-PC\Reyfen.Timbratune.Desktop.exe"
