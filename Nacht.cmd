@echo off
setlocal
pushd "%~dp0"
call "Skalierung\Nacht.cmd" %*
set "rc=%errorlevel%"
popd
exit /b %rc%
