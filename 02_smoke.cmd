@echo off
setlocal
cd /d "%~dp0"
rem Optional: N036_NO_PAUSE=1 skips the final pause (for scripted runs)
set "VENV_PY=.venv\Scripts\python.exe"

if not exist "%VENV_PY%" goto missing
"%VENV_PY%" -c "import sys;sys.exit(0 if sys.version_info[0]==3 and sys.version_info[1] in [11,12] else 1)"
if errorlevel 1 goto badvenv
"%VENV_PY%" -m pytest tests -q
if errorlevel 1 goto failed
set "RUN=outputs\demo_%RANDOM%_%RANDOM%"
if exist "%RUN%" set "RUN=outputs\demo_%RANDOM%_%RANDOM%"
"%VENV_PY%" -m audio_watermark demo --out "%RUN%"
if errorlevel 1 goto failed
echo Demo complete: %RUN%
if not "%N036_NO_PAUSE%"=="1" (echo Press any key to continue... & pause >nul)
exit /b 0

:missing
echo Run 01_setup.cmd first.
goto failed
:badvenv
echo [ERROR] .venv is not Python 3.11/3.12. Delete .venv and rerun 01_setup.cmd.
goto failed
:failed
echo Test or demo failed. Keep the error output; see README.md.
if not "%N036_NO_PAUSE%"=="1" (echo Press any key to continue... & pause >nul)
exit /b 1
