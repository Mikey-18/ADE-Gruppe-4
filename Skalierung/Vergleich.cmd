@echo off
setlocal
pushd "%~dp0"
python -B -X utf8 vergleich.py
popd
pause
