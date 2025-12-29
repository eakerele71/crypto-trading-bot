#!/usr/bin/env python3
"""
Simple Crypto Trading Bot Web Dashboard
A lightweight HTTP server for monitoring the trading bot
"""

import http.server
import socketserver
import json
import os
import re
from datetime import datetime
from urllib.parse import urlparse, parse_qs

class BotDashboardHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        parsed_path = urlparse(self.path)
        
        if parsed_path.path == '/':
            self.serve_dashboard()
        elif parsed_path.path == '/api/status':
            self.serve_api_status()
        elif parsed_path.path == '/api/signals':
            self.serve_api_signals()
        else:
            self.send_error(404)
    
    def serve_dashboard(self):
        """Serve the main dashboard HTML"""
        html = self.generate_dashboard_html()
        self.send_response(200)
        self.send_header('Content-type', 'text/html')
        self.end_headers()
        self.wfile.write(html.encode())
    
    def serve_api_status(self):
        """Serve bot status as JSON"""
        status = self.get_bot_status()
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(status).encode())
    
    def serve_api_signals(self):
        """Serve recent signals as JSON"""
        signals = self.get_recent_signals()
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(signals).encode())
    
    def get_latest_signal(self):
        """Get the most recent trading signal"""
        try:
            with open('logs/all.log', 'r') as f:
                lines = f.readlines()
            
            for line in reversed(lines):
                if 'SIGNAL' in line and ('BUY' in line or 'SELL' in line or 'HOLD' in line):
                    signal_data = {
                        'timestamp': self.extract_timestamp(line),
                        'side': 'HOLD',
                        'price': 0.0,
                        'confidence': 0.0
                    }
                    
                    if 'BUY' in line:
                        signal_data['side'] = 'BUY'
                    elif 'SELL' in line:
                        signal_data['side'] = 'SELL'
                    
                    price_match = re.search(r'"price":\s*([0-9.]+)', line)
                    confidence_match = re.search(r'"confidence":\s*([0-9.]+)', line)
                    
                    if price_match:
                        signal_data['price'] = float(price_match.group(1))
                    if confidence_match:
                        signal_data['confidence'] = float(confidence_match.group(1)) * 100
                    
                    return signal_data
            
            return None
        except FileNotFoundError:
            return None
    
    def get_recent_signals(self, count=10):
        """Get recent trading signals"""
        try:
            with open('logs/all.log', 'r') as f:
                lines = f.readlines()
            
            signals = []
            for line in reversed(lines):
                if 'SIGNAL' in line and ('BUY' in line or 'SELL' in line or 'HOLD' in line):
                    signal_data = {
                        'timestamp': self.extract_timestamp(line),
                        'side': 'HOLD',
                        'price': 0.0,
                        'confidence': 0.0
                    }
                    
                    if 'BUY' in line:
                        signal_data['side'] = 'BUY'
                    elif 'SELL' in line:
                        signal_data['side'] = 'SELL'
                    
                    price_match = re.search(r'"price":\s*([0-9.]+)', line)
                    confidence_match = re.search(r'"confidence":\s*([0-9.]+)', line)
                    
                    if price_match:
                        signal_data['price'] = float(price_match.group(1))
                    if confidence_match:
                        signal_data['confidence'] = float(confidence_match.group(1)) * 100
                    
                    signals.append(signal_data)
                    if len(signals) >= count:
                        break
            
            return signals
        except FileNotFoundError:
            return []
    
    def get_bot_status(self):
        """Get bot status"""
        latest_signal = self.get_latest_signal()
        recent_signals = self.get_recent_signals(5)
        
        return {
            'running': self.is_bot_running(),
            'latest_signal': latest_signal,
            'recent_signals': recent_signals,
            'timestamp': datetime.now().isoformat()
        }
    
    def is_bot_running(self):
        """Check if bot is running by looking at recent log activity"""
        try:
            with open('logs/all.log', 'r') as f:
                lines = f.readlines()
            
            if not lines:
                return False
            
            # Check if there's recent activity (within last 5 minutes)
            last_line = lines[-1]
            timestamp_match = re.search(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', last_line)
            
            if timestamp_match:
                last_time = datetime.strptime(timestamp_match.group(1), '%Y-%m-%d %H:%M:%S')
                time_diff = datetime.now() - last_time
                return time_diff.total_seconds() < 300  # 5 minutes
            
            return False
        except Exception as e:
            print(f"Error checking bot status: {e}")
            return False
    
    def extract_timestamp(self, line):
        """Extract timestamp from log line"""
        match = re.search(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', line)
        return match.group(1) if match else 'Unknown'
    
    def generate_dashboard_html(self):
        """Generate the dashboard HTML"""
        status = self.get_bot_status()
        
        return f'''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Crypto Trading Bot Dashboard</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 0; padding: 20px; background: #f5f5f5; }}
        .container {{ max-width: 1200px; margin: 0 auto; }}
        .header {{ background: #2c3e50; color: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; }}
        .card {{ background: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .status-running {{ color: #27ae60; }}
        .status-stopped {{ color: #e74c3c; }}
        .signal-buy {{ color: #27ae60; font-weight: bold; }}
        .signal-sell {{ color: #e74c3c; font-weight: bold; }}
        .signal-hold {{ color: #f39c12; font-weight: bold; }}
        .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; }}
        .refresh-btn {{ background: #3498db; color: white; border: none; padding: 10px 20px; border-radius: 4px; cursor: pointer; }}
        .refresh-btn:hover {{ background: #2980b9; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th, td {{ padding: 10px; text-align: left; border-bottom: 1px solid #ddd; }}
        th {{ background: #f8f9fa; }}
        .auto-refresh {{ position: fixed; top: 20px; right: 20px; background: #27ae60; color: white; padding: 10px; border-radius: 4px; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🤖 Crypto Trading Bot Dashboard</h1>
            <p>Real-time monitoring and control interface</p>
        </div>
        
        <div class="auto-refresh" id="autoRefresh">
            🔄 Auto-refresh: ON
        </div>
        
        <div class="grid">
            <div class="card">
                <h3>🔴 Bot Status</h3>
                <div class="{'status-running' if status['running'] else 'status-stopped'}">
                    <h2>{'🟢 RUNNING' if status['running'] else '🔴 STOPPED'}</h2>
                </div>
                <p><strong>Last Update:</strong> {datetime.now().strftime('%H:%M:%S')}</p>
                <button class="refresh-btn" onclick="location.reload()">Refresh Status</button>
            </div>
            
            <div class="card">
                <h3>📊 Latest Signal</h3>
                {self.format_signal_html(status['latest_signal']) if status['latest_signal'] else '<p>No signals available</p>'}
            </div>
        </div>
        
        <div class="card">
            <h3>📈 Recent Signals</h3>
            {self.format_signals_table(status['recent_signals'])}
        </div>
        
        <div class="card">
            <h3>🎛️ Quick Actions</h3>
            <div style="display: flex; gap: 10px; flex-wrap: wrap;">
                <button class="refresh-btn" onclick="window.open('/api/status', '_blank')">View API Status</button>
                <button class="refresh-btn" onclick="window.open('/api/signals', '_blank')">View Signals JSON</button>
                <button class="refresh-btn" onclick="toggleAutoRefresh()">Toggle Auto-Refresh</button>
            </div>
        </div>
        
        <div class="card">
            <h3>💡 Manual Commands</h3>
            <p><strong>Start Bot:</strong> <code>python main.py --config config_prod.yaml</code></p>
            <p><strong>Stop Bot:</strong> <code>taskkill /f /im python.exe</code></p>
            <p><strong>View Logs:</strong> <code>type logs\\all.log | findstr "SIGNAL"</code></p>
            <p><strong>Test API:</strong> <code>python test_api_connection.py</code></p>
        </div>
    </div>
    
    <script>
        let autoRefreshEnabled = true;
        let refreshInterval;
        
        function startAutoRefresh() {{
            if (autoRefreshEnabled) {{
                refreshInterval = setInterval(() => {{
                    location.reload();
                }}, 10000); // Refresh every 10 seconds
            }}
        }}
        
        function toggleAutoRefresh() {{
            autoRefreshEnabled = !autoRefreshEnabled;
            const indicator = document.getElementById('autoRefresh');
            
            if (autoRefreshEnabled) {{
                indicator.textContent = '🔄 Auto-refresh: ON';
                indicator.style.background = '#27ae60';
                startAutoRefresh();
            }} else {{
                indicator.textContent = '⏸️ Auto-refresh: OFF';
                indicator.style.background = '#95a5a6';
                clearInterval(refreshInterval);
            }}
        }}
        
        // Start auto-refresh on page load
        startAutoRefresh();
        
        // Click indicator to toggle
        document.getElementById('autoRefresh').addEventListener('click', toggleAutoRefresh);
    </script>
</body>
</html>
        '''
    
    def format_signal_html(self, signal):
        """Format signal for HTML display"""
        if not signal:
            return '<p>No signal data</p>'
        
        signal_class = f"signal-{signal['side'].lower()}"
        icon = {'BUY': '📈', 'SELL': '📉', 'HOLD': '⏸️'}.get(signal['side'], '❓')
        
        return f'''
            <div class="{signal_class}">
                <h2>{icon} {signal['side']}</h2>
            </div>
            <p><strong>Price:</strong> ${signal['price']:,.2f}</p>
            <p><strong>Confidence:</strong> {signal['confidence']:.1f}%</p>
            <p><strong>Time:</strong> {signal['timestamp']}</p>
        '''
    
    def format_signals_table(self, signals):
        """Format signals table for HTML"""
        if not signals:
            return '<p>No recent signals</p>'
        
        table_html = '''
            <table>
                <thead>
                    <tr>
                        <th>Time</th>
                        <th>Signal</th>
                        <th>Price</th>
                        <th>Confidence</th>
                    </tr>
                </thead>
                <tbody>
        '''
        
        for signal in signals:
            signal_class = f"signal-{signal['side'].lower()}"
            icon = {'BUY': '📈', 'SELL': '📉', 'HOLD': '⏸️'}.get(signal['side'], '❓')
            
            table_html += f'''
                <tr>
                    <td>{signal['timestamp'].split(' ')[1] if ' ' in signal['timestamp'] else signal['timestamp']}</td>
                    <td class="{signal_class}">{icon} {signal['side']}</td>
                    <td>${signal['price']:,.0f}</td>
                    <td>{signal['confidence']:.1f}%</td>
                </tr>
            '''
        
        table_html += '</tbody></table>'
        return table_html

def start_dashboard(port=None):
    """Start the dashboard server"""
    # Use Render's PORT environment variable or default to 8080
    if port is None:
        port = int(os.environ.get('PORT', 8080))
    
    print(f"🚀 Starting Crypto Trading Bot Dashboard")
    print(f"📊 Dashboard URL: http://localhost:{port}")
    print(f"🔧 Features: Live monitoring, signal tracking, API endpoints")
    print(f"⚠️  Note: This dashboard monitors your running bot")
    print(f"🔄 Auto-refresh: Every 10 seconds")
    print()
    print("Press Ctrl+C to stop the dashboard")
    print()
    
    # Bind to all interfaces for Render deployment
    with socketserver.TCPServer(("0.0.0.0", port), BotDashboardHandler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\\n👋 Dashboard stopped")

if __name__ == '__main__':
    start_dashboard()