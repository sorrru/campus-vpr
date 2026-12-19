@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto fallback
py -3.12 -c "import sys" >nul 2>nul
if not errorlevel 1 (
    py -3.12 start.py
    goto done
)
py -3.13 -c "import sys" >nul 2>nul
if not errorlevel 1 (
    py -3.13 start.py
    goto done
)
:fallback
python start.py
:done
if errorlevel 1 pause
