@echo off
setlocal
pushd "%~dp0"
python -X utf8 -B -u fortschritt.py --live
popd
