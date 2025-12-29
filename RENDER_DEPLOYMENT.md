# 🚀 Deploy to Render.com

Deploy your crypto trading bot dashboard to Render for permanent public hosting.

## 📋 Prerequisites

1. **GitHub Account** - Your code needs to be in a GitHub repository
2. **Render Account** - Sign up at https://render.com (free tier available)

## 🔧 Setup Steps

### 1. Push Code to GitHub

```bash
# Initialize git repository (if not already done)
git init
git add .
git commit -m "Initial crypto trading bot setup"

# Create repository on GitHub and push
git remote add origin https://github.com/yourusername/crypto-trading-bot.git
git branch -M main
git push -u origin main
```

### 2. Deploy to Render

1. **Go to Render Dashboard**: https://dashboard.render.com
2. **Click "New +"** → **"Web Service"**
3. **Connect GitHub** repository
4. **Configure Service**:
   - **Name**: `crypto-trading-bot-dashboard`
   - **Environment**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `python simple_dashboard.py`
   - **Plan**: `Free` (or paid for better performance)

### 3. Environment Variables (Optional)

Add these in Render dashboard under "Environment":
- `PYTHON_VERSION`: `3.11.0`
- `PORT`: `8080` (Render sets this automatically)

### 4. Deploy

- Click **"Create Web Service"**
- Render will automatically build and deploy
- You'll get a public URL like: `https://your-app.onrender.com`

## 🌐 Your Public Dashboard

Once deployed, your dashboard will be available 24/7 at your Render URL:
- **Live Bot Status**: Shows if your local bot is running
- **Trading Signals**: Displays recent signals from your bot
- **Auto-Refresh**: Updates every 10 seconds
- **Mobile Friendly**: Works on any device

## 📊 Dashboard Features

- 🟢 **Real-time Status**: Bot running/stopped indicator
- 📈 **Latest Signals**: Current trading recommendations  
- 📋 **Signal History**: Recent trading activity table
- 🔄 **Auto-Refresh**: Live updates every 10 seconds
- 📱 **Responsive**: Works on desktop, tablet, mobile

## 🔗 Integration with Local Bot

Your Render dashboard will monitor your local bot by reading the log files. To get live data:

1. **Keep your local bot running**: `python main.py --config config_prod.yaml`
2. **Dashboard reads logs**: Automatically displays bot status and signals
3. **Share the URL**: Anyone can view your bot's live status

## 💡 Pro Tips

### Free Tier Limitations
- **Sleep after 15 minutes** of inactivity
- **750 hours/month** (about 25 days)
- **Slower cold starts**

### Upgrade Benefits ($7/month)
- **Always online** - no sleeping
- **Faster performance**
- **Custom domains**
- **More resources**

### Keep Dashboard Active
Add this to your local bot to ping the dashboard:
```python
import requests
import time

def ping_dashboard():
    try:
        requests.get("https://your-app.onrender.com/api/status")
    except:
        pass

# Call every 10 minutes to keep dashboard awake
```

## 🛠️ Troubleshooting

### Build Fails
- Check `requirements.txt` has all dependencies
- Ensure Python version compatibility

### Dashboard Shows "Stopped"
- Make sure your local bot is running
- Check log files are being generated
- Verify file paths in dashboard code

### Slow Loading
- Free tier has cold starts
- Consider upgrading to paid plan
- Add keep-alive pings

## 🔒 Security Notes

- Dashboard is **read-only** - no one can control your bot
- Only displays public information (signals, status)
- Your API keys stay on your local machine
- Bot trading happens locally, not on Render

## 📈 Next Steps

1. **Deploy to Render** following steps above
2. **Share your URL** with friends/investors
3. **Monitor performance** via Render dashboard
4. **Consider upgrading** for 24/7 uptime

Your crypto trading bot dashboard will be live at a permanent URL that works from anywhere! 🎉