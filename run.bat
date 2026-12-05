@echo off
setlocal
cd /d "%~dp0"
set "PY="
if exist ".local\python-path.txt" set /p PY=<".local\python-path.txt"
if not defined PY if defined MESHSKETCH_PYTHON set "PY=%MESHSKETCH_PYTHON%"
if not defined PY (
  echo [MeshSketch Studio] Python interpreter is not configured.
  echo Create .local\python-path.txt containing the absolute path to Python 3.11,
  echo or set the MESHSKETCH_PYTHON environment variable.
  exit /b 1
)
"%PY%" "%~dp0launch.py" %*
exit /b %ERRORLEVEL%
