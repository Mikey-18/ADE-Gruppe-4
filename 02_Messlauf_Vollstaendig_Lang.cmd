@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0"
if "%~1"=="" (
    echo ========================================================================
    echo ACHTUNG: Vollstaendiger Langzeit-Messlauf ^(Woche / Monat / Jahr / 6 Jahre^)
    echo - Laedt echte KV8-Tagesarchive herunter ^(6 GB bis 2,37 TB^)
    echo - Dauert je nach Zeitraum viele Minuten bis viele Stunden / mehrere Naechte
    echo - Fuer die schnelle Vorabgabe-Demo stattdessen 01_Messlauf_Kurz_Demo.cmd nutzen!
    echo ========================================================================
    echo.
)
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
%PY_CMD% -X utf8 -B Skalierung\nacht.py %*
set "rc=%errorlevel%"
popd
if "%~1"=="" pause
exit /b %rc%
