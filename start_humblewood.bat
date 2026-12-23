@echo off
setlocal
cd /d "%~dp0"

echo ==================================================
echo   CFAM - Humblewood D^&D 5e AI DM Launcher
echo ==================================================
echo.

REM 1. Check for Python
where python >nul 2>&1
if %errorlevel% neq 0 (
    where py >nul 2>&1
    if %errorlevel% neq 0 (
        echo [ERROR] Python was not found in PATH.
        echo Please install Python 3.10+ from https://www.python.org/downloads/
        echo Make sure to check "Add Python to PATH" during installation.
        pause
        exit /b 1
    )
    set "PYTHON_CMD=py -3"
) else (
    set "PYTHON_CMD=python"
)

REM 2. Check for Node.js / npm
where npm >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Node.js / npm was not found in PATH.
    echo Please install Node.js 18+ from https://nodejs.org/
    pause
    exit /b 1
)

REM 3. Create Python virtual environment if missing
if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating Python virtual environment (.venv)...
    %PYTHON_CMD% -m venv .venv
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
) else (
    echo [1/4] Python virtual environment found.
)

REM 4. Install Python dependencies (first run or if marker missing)
if not exist ".venv\.deps_installed" (
    echo [2/4] Installing Python backend dependencies...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to install Python dependencies.
        pause
        exit /b 1
    )
    echo ok> ".venv\.deps_installed"
) else (
    echo [2/4] Python dependencies already installed.
)

REM 5. Create .env from .env.example if missing
if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo [3/4] Created .env from .env.example.
        echo       Tip: Open .env and add your GEMINI_API_KEY ^(or use the key icon in the app^).
    ) else (
        echo [3/4] .env.example not found, skipping .env creation.
    )
) else (
    echo [3/4] .env file found.
)

REM 6. Install frontend npm dependencies if missing
if not exist "ui\node_modules" (
    echo [4/4] Installing frontend UI dependencies ^(npm install^)...
    pushd ui
    call npm install
    if %errorlevel% neq 0 (
        popd
        echo [ERROR] Failed to install frontend dependencies.
        pause
        exit /b 1
    )
    popd
) else (
    echo [4/4] Frontend UI dependencies already installed.
)

echo.
echo Starting FastAPI backend on http://localhost:8000 ...
start "CFAM Backend (FastAPI)" cmd /k "cd /d ""%~dp0"" && "".venv\Scripts\python.exe"" app\run_server.py"

echo Starting React/Vite UI on http://localhost:3000 ...
start "CFAM Frontend (UI)" cmd /k "cd /d ""%~dp0ui"" && npm start"

echo.
echo Waiting for servers to start before opening your browser...
timeout /t 4 /nobreak >nul
start "" "http://localhost:3000"

echo.
echo ==================================================
echo   CFAM is running!
echo   - UI:       http://localhost:3000
echo   - API Docs: http://localhost:8000/docs
echo.
echo   To stop the app, close the "CFAM Backend" and
echo   "CFAM Frontend" terminal windows.
echo ==================================================
echo.
pause
