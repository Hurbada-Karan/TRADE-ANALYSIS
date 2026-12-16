@echo off
TITLE Bank Nifty Algo Trading Dashboard
COLOR 0A

echo ==================================================
echo   STARTING BANK NIFTY ALGO TRADING DASHBOARD
echo ==================================================
echo.

:: 1. Navigate directly to the directory containing this .bat file
cd /d "%~dp0"

:: 2. Activate virtual environment
if exist env\Scripts\activate.bat (
    call env\Scripts\activate.bat
) else (
    echo [ERROR] Virtual environment 'env' not found in %CD%
    pause
    exit
)

:: 3. Launch Streamlit using your app file
echo Launching Streamlit Dashboard...
streamlit run app.py

pause