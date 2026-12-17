@echo off
setlocal
pushd "%~dp0" || exit /b 1
echo pause>PAUSE.request
echo Pause requested at the next epoch boundary.
popd
