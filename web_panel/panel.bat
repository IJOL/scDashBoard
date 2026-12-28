@echo off
cd /d "%~dp0"
title Panel DZ
set PY=..\.venv\Scripts\python.exe
if not exist "%PY%" set PY=py -3
%PY% panel_dz.py
pause
