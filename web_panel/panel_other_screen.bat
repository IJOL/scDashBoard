@echo off
cd /d "%~dp0"
title Panel DZ en otra pantalla
set PY=..\.venv\Scripts\python.exe
if not exist "%PY%" set PY=py -3
%PY% ventana_edge.py --elegir
pause
