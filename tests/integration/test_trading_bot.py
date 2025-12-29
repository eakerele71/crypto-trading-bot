"""
Integration tests for the main trading bot orchestrator.

Tests end-to-end trading scenarios with mock data.
"""

import pytest
import tempfile
import os
from unittest.mock import Mock, MagicMock, patch
from datetime import datetime

from crypto_trading_bot.core.trading_bot import TradingBot, BotState
from crypto_trading_bot.core.binance_client import BinanceClient
from crypto_trading_bot.core.risk_manager import RiskManager
from crypto_trading_bot.models.market_data import Kline, Signal, SignalType


class MockBinanceClient:
    """Mock Binance client for testing."""
    
    def __init__(self, *args, **kwargs):
        self._connected = False
        self._balance = {'USDT': 10000.0, 'BTC': 1.0}
    
    def connect(self) -> bool:
        self._connected = True
        return True
    
    def disconnect(self) -> None:
        self._connected = False
    
    def is_connected(self) -> bool:
        return self._connected
    
    def get_account_balance(self, asset: str) -> float:
        return self._balance.get(asset, 0.0)
    
    def get_ticker_price(self, symbol: str) -> dict:
        return {'symbol': symbol, 'price': '50000.0'}
    
    def get_klines(self, symbol: str, interval: str, limit: int = 500, **kwargs) -> list:
        # Return mock kline data
        base_price = 50000.0
        klines = []
        for i in range(limit):
            price = base_price + (i * 10)
            klines.append([
                1609459200000 + (i * 3600000),  # Open time
                str(price),  # Open
                str(price + 100),  # High
                str(price - 50),  # Low
                str(price + 50),  # Close
                str(1000.0),  # Volume
                1609462800000 + (i * 3600000),  # Close time
                str(50000000.0),  # Quote volume
                100,  # Number of trades
                str(500.0),  # Taker buy base
                str(25000000.0),  # Taker buy quote
                '0'  # Ignore
            ])
        return klines
    
    def place_order(self, **kwargs) -> dict:
        return {
            'orderId': '12345',
            'status': 'FILLED',
            'executedQty': kwargs.get('quantity', 0.1)
        }


@pytest.fixture
def mock_config():
    """Create a mock configuration."""
    return {
        'api': {
            'key': 'test_key',
            'secret': 'test_secret',
            'testnet': True
        },
        'trading': {
            'symbol': 'BTCUSDT',
            'timeframe': '1h'
        },
        'strategy': {
            'short_ma_period': 5,
            'long_ma_period': 10,
            'buffer_size': 200
        },
        'risk': {
            'position_size_percent': 2.0,
            'max_position_size': 1000.0,
            'daily_loss_limit': 5.0,
            'stop_loss_percent': 2.0
        },
        'performance': {
            'update_interval_seconds': 1,
            'data_refresh_minutes': 5
        }
    }


@pytest.fixture
def temp_config_file(mock_config):
    """Create a temporary config file."""
    import yaml
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        yaml.dump(mock_config, f)
        config_path = f.name
    
    yield config_path
    
    # Cleanup
    try:
        os.unlink(config_path)
    except:
        pass


class TestTradingBotInitialization:
    """Tests for bot initialization."""
    
    def test_bot_initializes_in_stopped_state(self, temp_config_file):
        """Bot should initialize in STOPPED state."""
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            bot = TradingBot(config_path=temp_config_file)
            assert bot.state == BotState.STOPPED
    
    def test_bot_loads_config(self, temp_config_file):
        """Bot should load configuration correctly."""
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            bot = TradingBot(config_path=temp_config_file)
            assert bot.symbol == 'BTCUSDT'
            assert bot.interval == '1h'


class TestTradingBotLifecycle:
    """Tests for bot lifecycle management."""
    
    def test_start_initializes_components(self, temp_config_file):
        """Starting bot should initialize all components."""
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            with patch('crypto_trading_bot.core.trading_bot.BinanceClient', MockBinanceClient):
                bot = TradingBot(config_path=temp_config_file)
                
                result = bot.start()
                
                assert result == True
                assert bot.state == BotState.RUNNING
                assert bot.api_client is not None
                assert bot.strategy is not None
                assert bot.risk_manager is not None
                
                bot.stop()
    
    def test_stop_changes_state(self, temp_config_file):
        """Stopping bot should change state to STOPPED."""
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            with patch('crypto_trading_bot.core.trading_bot.BinanceClient', MockBinanceClient):
                bot = TradingBot(config_path=temp_config_file)
                bot.start()
                
                bot.stop()
                
                assert bot.state == BotState.STOPPED
    
    def test_pause_and_resume(self, temp_config_file):
        """Bot should support pause and resume."""
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            with patch('crypto_trading_bot.core.trading_bot.BinanceClient', MockBinanceClient):
                bot = TradingBot(config_path=temp_config_file)
                bot.start()
                
                bot.pause()
                assert bot.state == BotState.PAUSED
                
                bot.resume()
                assert bot.state == BotState.RUNNING
                
                bot.stop()


class TestTradingBotIteration:
    """Tests for trading iteration."""
    
    def test_run_iteration_increments_count(self, temp_config_file):
        """Each iteration should increment the counter."""
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            with patch('crypto_trading_bot.core.trading_bot.BinanceClient', MockBinanceClient):
                bot = TradingBot(config_path=temp_config_file)
                bot.start()
                
                initial_count = bot._iteration_count
                bot.run_iteration()
                
                assert bot._iteration_count == initial_count + 1
                
                bot.stop()
    
    def test_run_iteration_updates_timestamp(self, temp_config_file):
        """Each iteration should update the timestamp."""
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            with patch('crypto_trading_bot.core.trading_bot.BinanceClient', MockBinanceClient):
                bot = TradingBot(config_path=temp_config_file)
                bot.start()
                
                bot.run_iteration()
                
                assert bot._last_iteration_time is not None
                
                bot.stop()
    
    def test_iteration_returns_false_when_not_running(self, temp_config_file):
        """Iteration should return False when bot is not running."""
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            bot = TradingBot(config_path=temp_config_file)
            
            result = bot.run_iteration()
            
            assert result == False


class TestTradingBotStatus:
    """Tests for bot status reporting."""
    
    def test_get_status_returns_state(self, temp_config_file):
        """Status should include current state."""
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            with patch('crypto_trading_bot.core.trading_bot.BinanceClient', MockBinanceClient):
                bot = TradingBot(config_path=temp_config_file)
                bot.start()
                
                status = bot.get_status()
                
                assert 'state' in status
                assert status['state'] == 'running'
                assert 'symbol' in status
                assert 'iteration_count' in status
                
                bot.stop()
    
    def test_get_status_includes_api_connection(self, temp_config_file):
        """Status should include API connection state."""
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            with patch('crypto_trading_bot.core.trading_bot.BinanceClient', MockBinanceClient):
                bot = TradingBot(config_path=temp_config_file)
                bot.start()
                
                status = bot.get_status()
                
                assert 'api_connected' in status
                assert status['api_connected'] == True
                
                bot.stop()


class TestTradingBotErrorHandling:
    """Tests for error handling scenarios."""
    
    def test_handles_api_connection_failure(self, temp_config_file):
        """Bot should handle API connection failures gracefully."""
        class FailingClient(MockBinanceClient):
            def connect(self) -> bool:
                raise Exception("Connection failed")
        
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            with patch('crypto_trading_bot.core.trading_bot.BinanceClient', FailingClient):
                bot = TradingBot(config_path=temp_config_file)
                
                result = bot.start()
                
                assert result == False
                assert bot.state == BotState.ERROR
    
    def test_graceful_shutdown_on_error(self, temp_config_file):
        """Bot should perform graceful shutdown on critical errors."""
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            with patch('crypto_trading_bot.core.trading_bot.BinanceClient', MockBinanceClient):
                bot = TradingBot(config_path=temp_config_file)
                bot.start()
                
                # Simulate critical error threshold
                for _ in range(5):
                    bot.error_handler.record_error(
                        Exception("Critical error"),
                        severity=bot.error_handler.classify_error(Exception("system failure"))[1]
                    )
                
                # Should trigger shutdown
                assert bot.error_handler.should_shutdown() == True
                
                bot.stop()


class TestTradingBotIntegration:
    """Integration tests for complete trading scenarios."""
    
    def test_complete_trading_cycle(self, temp_config_file):
        """Test a complete trading cycle: start -> iterate -> stop."""
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            with patch('crypto_trading_bot.core.trading_bot.BinanceClient', MockBinanceClient):
                bot = TradingBot(config_path=temp_config_file)
                
                # Start
                assert bot.start() == True
                assert bot.state == BotState.RUNNING
                
                # Run several iterations
                for _ in range(3):
                    bot.run_iteration()
                
                assert bot._iteration_count >= 3
                
                # Get status
                status = bot.get_status()
                assert status['state'] == 'running'
                
                # Stop
                bot.stop()
                assert bot.state == BotState.STOPPED
    
    def test_multiple_start_stop_cycles(self, temp_config_file):
        """Bot should handle multiple start/stop cycles."""
        with patch('crypto_trading_bot.core.trading_bot.setup_logging'):
            with patch('crypto_trading_bot.core.trading_bot.BinanceClient', MockBinanceClient):
                bot = TradingBot(config_path=temp_config_file)
                
                for _ in range(3):
                    assert bot.start() == True
                    bot.run_iteration()
                    bot.stop()
                    assert bot.state == BotState.STOPPED


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
