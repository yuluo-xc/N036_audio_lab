@echo off
setlocal
cd /d "%~dp0"
rem Optional: N036_LIMIT overrides the default 10-sample cap.
rem The manifest argument is resolved to an absolute path relative to this folder.
set "VENV_PY=.venv\Scripts\python.exe"

if not exist "%VENV_PY%" goto novenv
if "%~1"=="" goto usage
set "MANIFEST=%~1"
for %%i in ("%MANIFEST%") do set "MANIFEST=%%~fi"
if not exist "%MANIFEST%" goto badmanifest
set "SUITE=%~2"
if "%SUITE%"=="" set "SUITE=smoke"
if not exist "configs\%SUITE%.json" goto badsuite
set "SPLIT=test"
if "%SUITE%"=="ablation" set "SPLIT=dev"
set "LIMIT=10"
if not "%N036_LIMIT%"=="" set "LIMIT=%N036_LIMIT%"
set "RUN=outputs\%SUITE%_%RANDOM%_%RANDOM%"
if exist "%RUN%" set "RUN=outputs\%SUITE%_%RANDOM%_%RANDOM%"
echo Manifest : %MANIFEST%
echo Suite    : configs\%SUITE%.json ^| split: %SPLIT% ^| limit: %LIMIT%
echo Output   : %RUN%
"%VENV_PY%" -m audio_watermark experiment --manifest "%MANIFEST%" --suite "configs\%SUITE%.json" --split %SPLIT% --out "%RUN%" --limit %LIMIT%
exit /b %errorlevel%

:novenv
echo Run 01_setup.cmd first.
if not "%N036_NO_PAUSE%"=="1" (echo Press any key to continue... & pause >nul)
exit /b 1
:usage
echo Usage: 04_experiments.cmd "path\to\manifest.json" [smoke^|tampering^|robustness^|ablation^|threshold]
echo Relative manifest paths are resolved against this project folder: %~dp0
echo This helper caps each run at 10 samples (set N036_LIMIT to change it); use the CLI for a full run.
if not "%N036_NO_PAUSE%"=="1" (echo Press any key to continue... & pause >nul)
exit /b 1
:badmanifest
echo [ERROR] Manifest not found: %MANIFEST%
if not "%N036_NO_PAUSE%"=="1" (echo Press any key to continue... & pause >nul)
exit /b 1
:badsuite
echo [ERROR] configs\%SUITE%.json not found.
if not "%N036_NO_PAUSE%"=="1" (echo Press any key to continue... & pause >nul)
exit /b 1
