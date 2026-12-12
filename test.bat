@echo off
rem Run the test suite:  test.bat            (all tests)
rem                       test.bat -q -k mesh (any pytest arguments)
setlocal
cd /d "%~dp0"
set "PY="
if exist ".local\python-path.txt" set /p PY=<".local\python-path.txt"
if not defined PY if defined MESHSKETCH_PYTHON set "PY=%MESHSKETCH_PYTHON%"
if not defined PY (
  echo [MeshSketch Studio] Python interpreter is not configured.
  pause
  exit /b 1
)
"%PY%" -m pytest %*
exit /b %ERRORLEVEL%
