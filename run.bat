@echo off
rem Start MeshSketch Studio without a terminal window behind it.
setlocal
cd /d "%~dp0"
set "PY="
if exist ".local\python-path.txt" set /p PY=<".local\python-path.txt"
if not defined PY if defined MESHSKETCH_PYTHON set "PY=%MESHSKETCH_PYTHON%"
if not defined PY (
  echo [MeshSketch Studio] Python interpreter is not configured.
  echo Create .local\python-path.txt containing the absolute path to Python 3.11,
  echo or set the MESHSKETCH_PYTHON environment variable.
  pause
  exit /b 1
)
rem pythonw.exe is the same interpreter without a console.  "start" hands the
rem window over to it and lets this script, and its console, close at once.
set "PYW=%PY:python.exe=pythonw.exe%"
if not exist "%PYW%" set "PYW=%PY%"
start "" "%PYW%" "%~dp0launch.py" %*
exit /b 0
