@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"

rem Select Python in this order:
rem   1. bundled portable runtime (client distribution)
rem   2. developer virtual environment (development checkout only)
rem   3. system Python (development checkout only, marked by DEVELOPMENT file)
set "PY="
if exist "runtime\Python\python.exe" set "PY=runtime\Python\python.exe"
if not defined PY if exist "app\venv\Scripts\python.exe" set "PY=app\venv\Scripts\python.exe"
if not defined PY if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"
if not defined PY if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY if exist "DEVELOPMENT" set "PY=python"

if not defined PY (
  echo.
  echo MotoShop cannot start: the bundled Python runtime is missing.
  echo The MotoShop package is incomplete.
  echo Extract the full MotoShop ZIP again, or contact your supplier.
  echo.
  pause
  exit /b 1
)

"%PY%" "%~dp0launcher.py" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
endlocal & exit /b %RC%
