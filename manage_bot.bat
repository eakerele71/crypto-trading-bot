@echo off
REM Crypto Trading Bot Management Script

:menu
cls
echo ========================================
echo   Crypto Trading Bot - Management Console
echo ========================================
echo.
echo 1. Start Bot (Foreground)
echo 2. Start Bot (Background)
echo 3. Stop Bot
echo 4. View Logs
echo 5. Check Status
echo 6. Edit Config
echo 7. Test Connection
echo 8. Exit
echo.
set /p choice="Select option (1-8): "

if "%choice%"=="1" goto start_foreground
if "%choice%"=="2" goto start_background
if "%choice%"=="3" goto stop_bot
if "%choice%"=="4" goto view_logs
if "%choice%"=="5" goto check_status
if "%choice%"=="6" goto edit_config
if "%choice%"=="7" goto test_connection
if "%choice%"=="8" goto exit
echo Invalid choice, please try again.
pause
goto menu

:start_foreground
echo Starting bot in foreground...
echo Press Ctrl+C to stop
python main.py --config config_prod.yaml
pause
goto menu

:start_background
echo Starting bot in background...
start /b python main.py --config config_prod.yaml
echo Bot started in background
pause
goto menu

:stop_bot
echo Stopping bot...
taskkill /f /im python.exe /fi "WINDOWTITLE eq main.py*"
echo Bot stopped
pause
goto menu

:view_logs
echo Opening log files...
if exist "logs\all.log" (
    notepad logs\all.log
) else (
    echo No log files found
)
pause
goto menu

:check_status
echo Checking bot status...
tasklist /fi "IMAGENAME eq python.exe" | findstr python.exe
if errorlevel 1 (
    echo Bot is NOT running
) else (
    echo Bot is running
)
pause
goto menu

:edit_config
echo Opening config file...
notepad config_prod.yaml
pause
goto menu

:test_connection
echo Testing API connection...
python test_api_connection.py
pause
goto menu

:exit
echo Goodbye!
exit