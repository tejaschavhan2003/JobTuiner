@echo off
REM One-time fix: add the Python user Scripts folder to your user PATH so the
REM installed `jt` command works from any terminal.
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$s = Join-Path $env:APPDATA 'Python\Python313\Scripts';" ^
  "$p = [Environment]::GetEnvironmentVariable('Path','User');" ^
  "if ([string]::IsNullOrEmpty($p)) { $p = '' }" ^
  "if (($p -split ';') -notcontains $s) {" ^
  "  [Environment]::SetEnvironmentVariable('Path', ($p.TrimEnd(';') + ';' + $s), 'User');" ^
  "  Write-Host ('Added to PATH: ' + $s)" ^
  "} else {" ^
  "  Write-Host ('Already on PATH: ' + $s)" ^
  "}" ^
  "Write-Host 'Open a NEW terminal window for the change to take effect.'"
