@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0"
where python >nul 2>&1
if %errorlevel%==0 (
    python -X utf8 -B Skalierung\nacht.py %*
) else (
    py -3 -X utf8 -B Skalierung\nacht.py %*
)
set "rc=%errorlevel%"
popd
if "%~1"=="" pause
exit /b %rc%
