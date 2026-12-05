@echo off
rem Read-only environment check. This script NEVER installs packages and never
rem modifies the Python/Conda environment, PATH or the registry.
setlocal
cd /d "%~dp0"
set "PY="
if exist ".local\python-path.txt" set /p PY=<".local\python-path.txt"
if not defined PY if defined MESHSKETCH_PYTHON set "PY=%MESHSKETCH_PYTHON%"
if not defined PY (
  echo [MeshSketch Studio] Python interpreter is not configured.
  echo Create .local\python-path.txt containing the absolute path to Python 3.11.
  exit /b 1
)
echo Using interpreter: %PY%
"%PY%" -c "import sys; print('Python', sys.version)"
"%PY%" -c "import importlib.util as u; names=['PySide6','numpy','PIL','pytest','pytestqt','PyInstaller']; print({n:(u.find_spec(n) is not None) for n in names})"
"%PY%" "%~dp0tools\check_env.py"
exit /b %ERRORLEVEL%
