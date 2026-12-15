@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0"
set "PY_CMD="
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
if not errorlevel 1 set "PY_CMD=python"
if not defined PY_CMD (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
    if not errorlevel 1 set "PY_CMD=py -3"
)
if not defined PY_CMD (
    echo Fehler: Python 3.9 oder neuer wurde nicht gefunden.
    echo Bitte Python installieren: https://www.python.org/downloads/
    popd
    if "%~1"=="" pause
    exit /b 1
)
%PY_CMD% -X utf8 -B ade.py demo %*
set "rc=%errorlevel%"
popd
if "%~1"=="" (
    echo.
    pause
)
exit /b %rc%
