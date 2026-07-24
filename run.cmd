@echo off
REM Open Conversion Studio (Pulsemo).
REM Usage from the repo root:  .\run.cmd
REM First launch creates .venv and installs the app if needed.
cd /d "%~dp0"

if not exist "%~dp0.venv\Scripts\python.exe" (
  echo First launch: creating .venv and installing Conversion Studio...
  where py >nul 2>&1
  if errorlevel 1 (
    echo Python 3.11 launcher "py" was not found.
    echo Install Python 3.11, then run .\run.cmd again.
    exit /b 1
  )
  py -3.11 -m venv "%~dp0.venv"
  if errorlevel 1 (
    echo Failed to create .venv with py -3.11.
    exit /b 1
  )
  "%~dp0.venv\Scripts\python.exe" -m pip install --upgrade pip
  "%~dp0.venv\Scripts\python.exe" -m pip install -e "%~dp0."
  if errorlevel 1 (
    echo Install failed.
    exit /b 1
  )
  echo Install complete.
)

"%~dp0.venv\Scripts\python.exe" -c "import hil_test_case_converter" >nul 2>&1
if errorlevel 1 (
  echo Package missing in .venv — reinstalling...
  "%~dp0.venv\Scripts\python.exe" -m pip install -e "%~dp0."
  if errorlevel 1 (
    echo Install failed.
    exit /b 1
  )
)

set QT_QPA_PLATFORM=
"%~dp0.venv\Scripts\python.exe" -m hil_test_case_converter %*
