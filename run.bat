@echo off
setlocal enabledelayedexpansion

:: ============================================================
::  Kestrel (AI-TUTOR) - Unified Workspace Launcher
:: ============================================================

cd /d "%~dp0"
title Kestrel (AI-TUTOR) Launcher

echo.
echo ============================================================
echo          KESTREL (AI-TUTOR) WORKSTATION LAUNCHER
echo ============================================================
echo.

:: 1. Detect Python Environment
set "PYTHON_CMD="

:: Check .venv
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import fastapi, PyQt6" >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_CMD=.venv\Scripts\python.exe"
        call ".venv\Scripts\activate.bat" >nul 2>&1
        echo [ENV] Using virtual environment: .venv
        goto :python_found
    )
)

:: Check venv
if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" -c "import fastapi, PyQt6" >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_CMD=venv\Scripts\python.exe"
        call "venv\Scripts\activate.bat" >nul 2>&1
        echo [ENV] Using virtual environment: venv
        goto :python_found
    )
)

:: Check system python
python -c "import fastapi, PyQt6" >nul 2>&1
if not errorlevel 1 (
    set "PYTHON_CMD=python"
    echo [ENV] Using system Python with required packages
    goto :python_found
)

:: Fallbacks if packages weren't found in quick test
if exist ".venv\Scripts\python.exe" (
    set "PYTHON_CMD=.venv\Scripts\python.exe"
    call ".venv\Scripts\activate.bat" >nul 2>&1
    echo [ENV] Defaulting to .venv\Scripts\python.exe
    goto :python_found
)
if exist "venv\Scripts\python.exe" (
    set "PYTHON_CMD=venv\Scripts\python.exe"
    call "venv\Scripts\activate.bat" >nul 2>&1
    echo [ENV] Defaulting to venv\Scripts\python.exe
    goto :python_found
)
where python >nul 2>&1
if not errorlevel 1 (
    set "PYTHON_CMD=python"
    echo [ENV] Defaulting to system python
    goto :python_found
)

echo [ERROR] Python not found on PATH or in virtual environment (.venv / venv).
echo Please install Python 3.10+ and dependencies before running.
echo.
pause
exit /b 1

:python_found

:: 2. Set PYTHONPATH and PATH
set "PYTHONPATH=%~dp0;%PYTHONPATH%"
if exist "%~dp0tectonic.exe" (
    set "PATH=%~dp0;%PATH%"
)

:: 3. Check for .env file
if not exist "backend\.env" (
    if exist "backend\.env.example" (
        echo [CONFIG] backend\.env not found. Creating from .env.example...
        copy "backend\.env.example" "backend\.env" >nul
        echo [CONFIG] backend\.env created. Please configure your API keys if needed.
    )
)

:: 4. Parse Command Line Arguments
set "MODE=%~1"

if /i "[!MODE!]"=="[help]" goto show_help
if /i "[!MODE!]"=="[--help]" goto show_help
if /i "[!MODE!]"=="[-h]" goto show_help
if /i "[!MODE!]"=="[/?]" goto show_help
if /i "[!MODE!]"=="[backend]" goto run_backend_only
if /i "[!MODE!]"=="[server]" goto run_backend_only
if /i "[!MODE!]"=="[app]" goto run_app_only
if /i "[!MODE!]"=="[client]" goto run_app_only
if /i "[!MODE!]"=="[test]" goto run_tests
if /i "[!MODE!]"=="[tests]" goto run_tests

:: Default: Run Everything (Backend Server + Desktop Client)
:run_all
echo [1/2] Starting Backend Server (FastAPI / Manim / LaTeX pipeline)...
start "Kestrel - Backend Server" cmd /k "title Kestrel - Backend Server && "!PYTHON_CMD!" backend\local_server.py"

echo [INFO] Waiting for Backend Server to initialize...
timeout /t 3 /nobreak >nul

echo [2/2] Launching Kestrel Desktop Application (PyQt6 Client)...
echo.
echo ============================================================
echo   Application running. Close the desktop window to exit.
echo ============================================================
echo.

"!PYTHON_CMD!" app\main.py

echo.
echo ============================================================
echo   Kestrel Desktop Application has closed.
echo ============================================================
choice /c YN /t 5 /d Y /m "Would you like to close the Backend Server window as well?"
if !errorlevel! equ 1 (
    echo [INFO] Terminating Backend Server...
    taskkill /fi "WINDOWTITLE eq Kestrel - Backend Server*" /t /f >nul 2>&1
    echo [INFO] Done.
) else (
    echo [INFO] Backend Server is still running in its window.
)

timeout /t 2 >nul
exit /b 0

:run_backend_only
echo Starting Backend Server in foreground...
"!PYTHON_CMD!" backend\local_server.py
exit /b %errorlevel%

:run_app_only
echo Launching Desktop Application in foreground...
"!PYTHON_CMD!" app\main.py
exit /b %errorlevel%

:run_tests
shift
set "TEST_ARGS=%1 %2 %3 %4 %5 %6 %7 %8 %9"
if "%TEST_ARGS: =%"=="" (
    echo Running Pytest test suite...
    "!PYTHON_CMD!" -m pytest tests/ -v
) else (
    echo Running Pytest with arguments: %TEST_ARGS%...
    "!PYTHON_CMD!" -m pytest %TEST_ARGS%
)
exit /b %errorlevel%

:show_help
echo.
echo Usage: run.bat [MODE]
echo.
echo Modes:
echo   (no arguments)   Start Backend Server in background and launch Desktop Application
echo   backend, server  Run only the FastAPI backend pipeline server in foreground
echo   app, client      Run only the PyQt6 Desktop Application in foreground
echo   test, tests      Run the test suite via pytest
echo   help, -h, --help Show this help message
echo.
exit /b 0
