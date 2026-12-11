@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt
if errorlevel 1 goto done
python finish_experiments.py
:done
pause
