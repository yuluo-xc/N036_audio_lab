@echo off
setlocal
cd /d "%~dp0"
rem Optional: N036_HOST / N036_PORT override the default 127.0.0.1:8000
rem Optional: N036_NO_PAUSE=1 skips the pause on failure
set "VENV_PY=.venv\Scripts\python.exe"

if not exist "%VENV_PY%" goto missing
set "HOST=127.0.0.1"
if not "%N036_HOST%"=="" set "HOST=%N036_HOST%"
set "PORT=8000"
if not "%N036_PORT%"=="" set "PORT=%N036_PORT%"
echo Open http://%HOST%:%PORT% after the server starts. Ctrl+C stops the server.
"%VENV_PY%" -m audio_watermark serve --host %HOST% --port %PORT%
if errorlevel 1 goto failed
exit /b 0

:missing
echo Run 01_setup.cmd first.
goto failed
:failed
echo Server failed. Try a free port: set "N036_PORT=8001" ^&^& 03_web.cmd
if not "%N036_NO_PAUSE%"=="1" (echo Press any key to continue... & pause >nul)
exit /b 1
