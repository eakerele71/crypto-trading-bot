# 🤖 Crypto Trading Bot

A sophisticated cryptocurrency trading bot with web dashboard and public sharing capabilities.

## ⚡ Quick Start

### 1. Run the Bot
```bash
run_bot.bat
```
Choose from 6 options:
1. **Start Bot Only** - Run trading bot
2. **Start Dashboard Only** - Web interface at http://localhost:8080
3. **Start Bot + Dashboard** - Both together
4. **Create Public Link** - Share dashboard via ngrok (temporary)
5. **Start Everything** - Bot + Dashboard + Public Link
6. **Deploy to Render** - Permanent 24/7 hosting ⭐

### 2. Configuration
- **Testnet Mode**: Safe testing (no real money) ✅
- **Live Trading**: Edit `config_prod.yaml` with your API keys
- **Binance API**: Get keys from https://binance.com/api-management

## 🌐 Public Dashboard

**Option 1: Temporary Link (ngrok)**
1. Run `run_bot.bat` → Option 4 or 5
2. Get temporary URL like: `https://abc123.ngrok.io`
3. Share the URL - works until you close it

**Option 2: Permanent Hosting (Render) ⭐ RECOMMENDED**
1. Run `run_bot.bat` → Option 6
2. Follow deployment guide to get permanent URL
3. Dashboard stays online 24/7 - perfect for sharing!

**Dashboard Features:**
- 🟢 Live bot status (Running/Stopped)
- 📊 Latest trading signals
- 📈 Recent activity table
- 🔄 Auto-refresh every 10 seconds

## 🛠️ Essential Files

**Core Files:**
- `main.py` - Bot entry point
- `simple_dashboard.py` - Web dashboard
- `config_prod.yaml` - Bot configuration
- `run_bot.bat` - All-in-one launcher
- `crypto_trading_bot/` - Bot source code

**Management:**
- `restart_ngrok.bat` - Restart public tunnel
- `deploy_local.bat` - Local deployment
- `manage_bot.bat` - Container management

## 🔧 Advanced Setup

### Windows Service
```bash
setup_windows_service.bat
```

### Scheduled Task
```bash
setup_scheduled_task.bat
```

### Manual Commands
```bash
# Start bot
python main.py --config config_prod.yaml

# Start dashboard
python simple_dashboard.py

# Create public tunnel (requires ngrok account)
ngrok http 8080
```

## 📊 Features

- **Automated Trading**: Moving average strategies
- **Risk Management**: Position sizing, stop-loss, daily limits
- **Real-time Data**: Live Binance market feeds
- **Web Dashboard**: Beautiful monitoring interface
- **Public Sharing**: Share live status via secure tunnel
- **Testnet Support**: Safe testing environment
- **Comprehensive Logging**: Detailed activity tracking

## 🔒 Safety

- ✅ **Testnet Mode**: Default safe testing (no real money)
- ✅ **Position Limits**: Maximum position size controls
- ✅ **Stop-Loss**: Automatic loss protection
- ✅ **Daily Limits**: Circuit breaker protection
- ✅ **Error Recovery**: Graceful failure handling

## 📝 Configuration Example

```yaml
api:
  key: "your_binance_api_key"
  secret: "your_binance_secret"
  testnet: true  # Safe mode - no real trading

trading:
  symbol: "BTCUSDT"
  timeframe: "1h"

risk:
  position_size_percent: 2.0
  stop_loss_percent: 2.0
  daily_loss_limit: 5.0
```

## 🚀 Getting Started

1. **Download**: Get the bot files
2. **Install**: `pip install -r requirements.txt`
3. **Configure**: Edit `config_prod.yaml` (optional - works with defaults)
4. **Run**: Execute `run_bot.bat` and choose option 5
5. **Share**: Copy the public URL and share with anyone!

## ⚠️ Disclaimer

Educational software. Cryptocurrency trading involves risk. Authors not responsible for financial losses.