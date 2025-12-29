@echo off
echo ========================================
echo   🚀 Deploy to Render.com
echo ========================================
echo.
echo This will help you deploy your dashboard to Render for permanent hosting.
echo.
echo STEP 1: Push to GitHub
echo ------------------------
echo 1. Create a new repository on GitHub
echo 2. Run these commands in your project folder:
echo.
echo    git init
echo    git add .
echo    git commit -m "Initial crypto trading bot setup"
echo    git remote add origin https://github.com/YOURUSERNAME/YOURREPO.git
echo    git branch -M main
echo    git push -u origin main
echo.
echo STEP 2: Deploy on Render
echo -------------------------
echo 1. Go to: https://dashboard.render.com
echo 2. Click "New +" → "Web Service"
echo 3. Connect your GitHub repository
echo 4. Use these settings:
echo    - Name: crypto-trading-bot-dashboard
echo    - Environment: Python 3
echo    - Build Command: pip install -r requirements.txt
echo    - Start Command: python simple_dashboard.py
echo    - Plan: Free (or paid for better performance)
echo.
echo STEP 3: Get Your URL
echo --------------------
echo After deployment, you'll get a permanent URL like:
echo https://crypto-trading-bot-dashboard.onrender.com
echo.
echo This URL will work 24/7 and you can share it with anyone!
echo.
echo 📖 Full instructions: See RENDER_DEPLOYMENT.md
echo.
pause