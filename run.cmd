@echo off
REM Open Conversion Studio (Pulsemo).
REM Usage from the repo root:  .\run.cmd
cd /d "%~dp0"

if exist "%~dp0.venv\Scripts\python.exe" (
  set "PY=%~dp0.venv\Scripts\python.exe"
) else (
  echo No .venv found. Create one first:
  echo   py -3.11 -m venv .venv
  echo   .\.venv\Scripts\Activate.ps1
  echo   python -m pip install -e ".[dev]"
  exit /b 1
)

set QT_QPA_PLATFORM=
"%PY%" -m hil_test_case_converter %*
