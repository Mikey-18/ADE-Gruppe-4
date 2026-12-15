@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0"
call "Skalierung\Nacht.cmd" %*
set "rc=%errorlevel%"
popd
exit /b %rc%
