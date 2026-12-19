@echo off
REM ============================================================
REM  JobTuiner installer (Windows)
REM  Run from the app folder:  double-click, or: install.cmd
REM  Creates .venv, installs all dependencies, wires the `jt` command.
REM ============================================================
setlocal
cd /d "%~dp0"
echo JobTuiner installer (Windows)
echo --------------------------------------------

where python >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python not found. Install Python 3.12+ from https://python.org
  echo        and tick "Add python.exe to PATH" during setup.
  exit /b 1
)
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" 2>nul
if errorlevel 1 (
  echo ERROR: Python 3.12+ is required. Please upgrade Python.
  exit /b 1
)

if not exist ".venv" (
  echo Creating virtual environment...
  python -m venv .venv
)
echo Installing dependencies - this downloads a few hundred MB and can take a while...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -e .
if errorlevel 1 (
  echo ERROR: dependency install failed. Check your internet connection and retry.
  exit /b 1
)
type nul > ".venv\.jt_ok"

echo Making the `jt` command available from any terminal...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d = '%~dp0'.TrimEnd('\');" ^
  "$p = [Environment]::GetEnvironmentVariable('Path','User');" ^
  "if ([string]::IsNullOrEmpty($p)) { $p = '' }" ^
  "if (($p -split ';') -notcontains $d) {" ^
  "  [Environment]::SetEnvironmentVariable('Path', ($p.TrimEnd(';') + ';' + $d), 'User');" ^
  "  Write-Host ('Added to PATH: ' + $d)" ^
  "} else {" ^
  "  Write-Host ('Already on PATH: ' + $d)" ^
  "}"

echo.
echo Health check:
".venv\Scripts\python.exe" -m jobtuiner doctor
echo.
echo Done. Open a NEW terminal and run:  jt
endlocal
