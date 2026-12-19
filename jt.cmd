@echo off
cd /d "%~dp0"
if exist ".venv\.jt_ok" (
  ".venv\Scripts\python.exe" -m jobtuiner %*
) else (
  python -m jobtuiner %*
)
