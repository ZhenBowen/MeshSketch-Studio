@echo off
setlocal
cd /d "%~dp0"
set "PY="
if exist ".local\python-path.txt" set /p PY=<".local\python-path.txt"
if not defined PY if defined MESHSKETCH_PYTHON set "PY=%MESHSKETCH_PYTHON%"
if not defined PY (
  echo [MeshSketch Studio] Python interpreter is not configured.
  exit /b 1
)
"%PY%" "%~dp0tests\run_tests.py" %*
exit /b %ERRORLEVEL%
