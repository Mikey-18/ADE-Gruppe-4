@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0"
where python >nul 2>&1
if %errorlevel%==0 (
    python -X utf8 -B ade.py demo %*
) else (
    py -3 -X utf8 -B ade.py demo %*
)
set "rc=%errorlevel%"
popd
if "%~1"=="" (
    echo.
    pause
)
exit /b %rc%
