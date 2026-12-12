@echo off
setlocal
pushd "%~dp0"
python -X utf8 -B nacht.py %*
set "ret=%errorlevel%"
popd
if "%~1"=="" pause
exit /b %ret%
