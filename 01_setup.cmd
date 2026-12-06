@echo off
setlocal
cd /d "%~dp0"
rem Optional: N036_PYTHON = path to a Python 3.11/3.12 interpreter
rem Optional: N036_ISOLATED=1 creates a fully isolated venv (no conda packages reused)
rem Optional: N036_NO_PAUSE=1 skips the final pause (for scripted runs)
set "VENV_PY=.venv\Scripts\python.exe"

if not exist "%VENV_PY%" goto create
"%VENV_PY%" -c "import sys;sys.exit(0 if sys.version_info[0]==3 and sys.version_info[1] in [11,12] else 1)"
if errorlevel 1 goto badvenv
goto install

:create
set "BASE_PY=%N036_PYTHON%"
if "%BASE_PY%"=="" set "BASE_PY=python"
"%BASE_PY%" -c "import sys;sys.exit(0 if sys.version_info[0]==3 and sys.version_info[1] in [11,12] else 1)" 2>nul
if errorlevel 1 goto badpython
set "VENV_OPTS=--system-site-packages"
if "%N036_ISOLATED%"=="1" set "VENV_OPTS="
echo Creating .venv using "%BASE_PY%" %VENV_OPTS%
"%BASE_PY%" -m venv %VENV_OPTS% .venv
if errorlevel 1 goto failed
goto install

:install
"%VENV_PY%" -m pip install --timeout 180 -e ".[test]"
if errorlevel 1 goto failed
"%VENV_PY%" -m audio_watermark doctor
if errorlevel 1 goto failed
echo Setup complete. Next: 02_smoke.cmd or 03_web.cmd
if not "%N036_NO_PAUSE%"=="1" (echo Press any key to continue... & pause >nul)
exit /b 0

:badvenv
echo [ERROR] Existing .venv is not Python 3.11/3.12. Delete .venv and rerun 01_setup.cmd.
goto failed
:badpython
echo [ERROR] "%BASE_PY%" is not Python 3.11/3.12 (another Python may be first on PATH).
echo Set N036_PYTHON first, for example:
echo   set "N036_PYTHON=D:\ProgramData\anaconda3\python.exe"
echo   ^&^& 01_setup.cmd
goto failed
:failed
echo Setup failed. See README.md.
if not "%N036_NO_PAUSE%"=="1" (echo Press any key to continue... & pause >nul)
exit /b 1
