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
