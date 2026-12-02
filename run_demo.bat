@echo off
rem =====================================================================
rem Launch NIR Demonstration Server (CatBoost + FP-Growth + BIM + MPT)
rem =====================================================================

set OPENBLAS_NUM_THREADS=1
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    set "PY_BIN=.venv\Scripts\python.exe"
) else (
    set "PY_BIN=py -3"
)

echo Starting NIR Demonstration Server...
echo Python binary: %PY_BIN%

start "" http://localhost:8000
%PY_BIN% server.py

if errorlevel 1 (
    echo.
    echo Server exited with an error.
    pause
)
