@echo off
REM Setup Windows Scheduled Task for Crypto Trading Bot

echo ========================================
echo   Crypto Trading Bot - Scheduled Task Setup
echo ========================================

REM Get current directory
set "CURRENT_DIR=%cd%"
set "PYTHON_PATH=%CURRENT_DIR%\main.py"
set "CONFIG_PATH=%CURRENT_DIR%\config_prod.yaml"

REM Create scheduled task
echo Creating scheduled task...
schtasks /create /tn "CryptoTradingBot" /tr "python \"%PYTHON_PATH%\" --config \"%CONFIG_PATH%\"" /sc onstart /ru "SYSTEM" /f

if errorlevel 1 (
    echo ERROR: Failed to create scheduled task
    echo Try running as Administrator
    pause
    exit /b 1
)

echo.
echo Scheduled task created successfully!
echo.
echo The bot will now start automatically when Windows boots.
echo.
echo Task Management Commands:
echo   schtasks /run /tn "CryptoTradingBot"     - Start now
echo   schtasks /end /tn "CryptoTradingBot"     - Stop task
echo   schtasks /delete /tn "CryptoTradingBot"  - Remove task
echo.
echo You can also manage it in Task Scheduler (taskschd.msc)
echo.
pause