@echo off
rem Build the portable onedir release with PyInstaller.
setlocal
cd /d "%~dp0"
set "PY="
if exist ".local\python-path.txt" set /p PY=<".local\python-path.txt"
if not defined PY if defined MESHSKETCH_PYTHON set "PY=%MESHSKETCH_PYTHON%"
if not defined PY (
  echo [MeshSketch Studio] Python interpreter is not configured.
  exit /b 1
)
"%PY%" -m PyInstaller --noconfirm --clean --distpath "%~dp0dist" --workpath "%~dp0build" "%~dp0packaging\MeshSketchStudio.spec"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo [MeshSketch Studio] Build failed with code %RC%.
  exit /b %RC%
)
echo [MeshSketch Studio] Build finished: dist\MeshSketchStudio\MeshSketchStudio.exe
exit /b 0
