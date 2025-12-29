@echo off
echo ========================================
echo   🤖 Crypto Trading Bot Launcher
echo ========================================
echo.
echo Choose an option:
echo 1. Start Bot Only
echo 2. Start Dashboard Only  
echo 3. Start Bot + Dashboard
echo 4. Create Public Link (ngrok)
echo 5. Start Everything (Bot + Dashboard + Public Link)
echo 6. Deploy to Render (Permanent Hosting)
echo.
set /p choice="Enter your choice (1-6): "

if "%choice%"=="1" (
    echo Starting bot...
    python main.py --config config_prod.yaml
) else if "%choice%"=="2" (
    echo Starting dashboard...
    python simple_dashboard.py
) else if "%choice%"=="3" (
    echo Starting bot and dashboard...
    start "Trading Bot" python main.py --config config_prod.yaml
    timeout /t 3 /nobreak >nul
    python simple_dashboard.py
) else if "%choice%"=="4" (
    echo Creating public tunnel...
    .\ngrok http 8080
) else if "%choice%"=="5" (
    echo Starting everything...
    start "Trading Bot" python main.py --config config_prod.yaml
    timeout /t 3 /nobreak >nul
    start "Dashboard" python simple_dashboard.py
    timeout /t 2 /nobreak >nul
    echo.
    echo Public URL will appear below:
    .\ngrok http 8080
) else if "%choice%"=="6" (
    echo.
    echo 🚀 Deploy to Render for Permanent Hosting
    echo ========================================
    echo.
    echo 1. Push your code to GitHub
    echo 2. Go to https://dashboard.render.com
    echo 3. Create new Web Service from your GitHub repo
    echo 4. Use these settings:
    echo    - Build Command: pip install -r requirements.txt
    echo    - Start Command: python simple_dashboard.py
    echo    - Environment: Python 3
    echo.
    echo 📖 Full instructions: See RENDER_DEPLOYMENT.md
    echo.
    echo Your dashboard will be live 24/7 at a permanent URL!
    echo Perfect for sharing with investors or monitoring remotely.
    echo.
    pause
) else (
    echo Invalid choice. Please run again and choose 1-6.
    pause
)