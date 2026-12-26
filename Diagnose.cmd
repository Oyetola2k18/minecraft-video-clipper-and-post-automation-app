@echo off
setlocal
pushd "%~dp0"
"runtime\python.exe" -B -I -m minecraft_studio.diagnostics
if errorlevel 1 echo Check the first error above. A fresh extraction may fix missing files.
popd
pause
