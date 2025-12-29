@echo off
REM Local Production Deployment Script for Crypto Trading Bot

echo ========================================
echo   Crypto Trading Bot - Local Deployment
echo ========================================

REM Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    pause
    exit /b 1
)

REM Install dependencies
echo Installing dependencies...
pip install -r requirements.txt

REM Create production config
if not exist "config_prod.yaml" (
    echo Creating production config...
    copy config.example.yaml config_prod.yaml
    echo.
    echo IMPORTANT: Edit config_prod.yaml with your LIVE API keys!
    echo Set testnet: false for live trading
    echo.
    pause
)

REM Run bot
echo Starting Crypto Trading Bot...
echo Press Ctrl+C to stop
python main.py --config config_prod.yaml

pause