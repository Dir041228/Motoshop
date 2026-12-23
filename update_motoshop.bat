@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"

set "PY="
if exist "runtime\Python\python.exe" set "PY=runtime\Python\python.exe"
if not defined PY if exist "app\venv\Scripts\python.exe" set "PY=app\venv\Scripts\python.exe"
if not defined PY if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"
if not defined PY if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY if exist "DEVELOPMENT" set "PY=python"

if not defined PY (
  echo.
  echo MotoShop cannot update: the bundled Python runtime is missing.
  echo The MotoShop package is incomplete.
  echo Extract the full MotoShop ZIP again, or contact your supplier.
  echo.
  pause
  exit /b 1
)

"%PY%" "%~dp0launcher.py" --update "%~dp0update" %*
set "RC=%ERRORLEVEL%"
pause
endlocal & exit /b %RC%
