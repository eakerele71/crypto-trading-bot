@echo off
echo Killing any existing ngrok processes...
taskkill /f /im ngrok.exe 2>nul
timeout /t 2 /nobreak >nul
echo.
echo Starting fresh ngrok tunnel on port 8080...
.\ngrok http 8080