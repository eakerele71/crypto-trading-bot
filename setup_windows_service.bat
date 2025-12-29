@echo off
REM Windows Service Setup for Crypto Trading Bot

echo ========================================
echo   Crypto Trading Bot - Windows Service Setup
echo ========================================

REM Check if running as administrator
net session >nul 2>&1
if errorlevel 1 (
    echo ERROR: This script must be run as Administrator
    echo Right-click and select "Run as administrator"
    pause
    exit /b 1
)

REM Install required Windows service dependencies
echo Installing Windows service dependencies...
pip install pywin32

REM Install the service
echo Installing Crypto Trading Bot as Windows Service...
python install_service.py install

REM Start the service
echo Starting the service...
python install_service.py start

echo.
echo Service installed and started successfully!
echo.
echo Service Management Commands:
echo   python install_service.py start    - Start service
echo   python install_service.py stop     - Stop service  
echo   python install_service.py restart  - Restart service
echo   python install_service.py remove   - Uninstall service
echo.
echo Check Windows Services (services.msc) for "Crypto Trading Bot Service"
echo Logs will be in Windows Event Viewer under Application logs
echo.
pause