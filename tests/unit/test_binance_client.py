"""
Unit tests for the Binance API client.

Tests authentication, connection handling, and error scenarios
for the BinanceClient wrapper class.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from crypto_trading_bot.core.binance_client import (
    BinanceClient, 
    BinanceClientError, 
    BinanceAuthenticationError, 
    BinanceNetworkError,
    BinanceRateLimitError
)


class TestBinanceClientAuthentication:
    """Test Binance client authentication functionality."""
    
    def test_successful_authentication_testnet(self):
        """Test successful authentication with testnet."""
        with patch('crypto_trading_bot.core.binance_client.Client') as mock_client_class:
            # Mock the client instance
            mock_client = Mock()
            mock_client.get_account.return_value = {
                'accountType': 'SPOT',
                'balances': []
            }
            mock_client_class.return_value = mock_client
            
            # Create and connect client
            client = BinanceClient(
                api_key="test_key",
                api_secret="test_secret",
                testnet=True
            )
            
            result = client.connect()
            
            # Verify connection was successful
            assert result is True
            assert client.is_connected() is True
            
            # Verify client was created with correct parameters
            mock_client_class.assert_called_once_with(
                api_key="test_key",
                api_secret="test_secret",
                testnet=True
            )
            
            # Verify account info was called for authentication test
            mock_client.get_account.assert_called_once()
    
    def test_successful_authentication_live(self):
        """Test successful authentication with live trading."""
        with patch('crypto_trading_bot.core.binance_client.Client') as mock_client_class:
            # Mock the client instance
            mock_client = Mock()
            mock_client.get_account.return_value = {
                'accountType': 'SPOT',
                'balances': []
            }
            mock_client_class.return_value = mock_client
            
            # Create and connect client
            client = BinanceClient(
                api_key="test_key",
                api_secret="test_secret",
                testnet=False
            )
            
            result = client.connect()
            
            # Verify connection was successful
            assert result is True
            assert client.is_connected() is True
            
            # Verify client was created without testnet parameter
            mock_client_class.assert_called_once_with(
                api_key="test_key",
                api_secret="test_secret"
            )
    
    def test_authentication_failure_invalid_api_key(self):
        """Test authentication failure with invalid API key."""
        with patch('crypto_trading_bot.core.binance_client.Client') as mock_client_class:
            # Mock the client instance to raise authentication error
            mock_client = Mock()
            mock_client.get_account.side_effect = Exception("Invalid API-key, IP, or permissions for action")
            mock_client_class.return_value = mock_client
            
            # Create client
            client = BinanceClient(
                api_key="invalid_key",
                api_secret="invalid_secret",
                testnet=True
            )
            
            # Verify authentication failure
            with pytest.raises(BinanceAuthenticationError) as exc_info:
                client.connect()
            
            assert "Authentication failed" in str(exc_info.value)
            assert client.is_connected() is False
    
    def test_authentication_failure_invalid_signature(self):
        """Test authentication failure with invalid signature."""
        with patch('crypto_trading_bot.core.binance_client.Client') as mock_client_class:
            # Mock the client instance to raise signature error
            mock_client = Mock()
            mock_client.get_account.side_effect = Exception("Signature for this request is not valid")
            mock_client_class.return_value = mock_client
            
            # Create client
            client = BinanceClient(
                api_key="test_key",
                api_secret="wrong_secret",
                testnet=True
            )
            
            # Verify authentication failure
            with pytest.raises(BinanceAuthenticationError) as exc_info:
                client.connect()
            
            assert "Authentication failed" in str(exc_info.value)
            assert client.is_connected() is False
    
    def test_network_error_during_connection(self):
        """Test network error during connection."""
        with patch('crypto_trading_bot.core.binance_client.Client') as mock_client_class:
            # Mock the client instance to raise network error
            mock_client = Mock()
            mock_client.get_account.side_effect = Exception("Network error: Connection timeout")
            mock_client_class.return_value = mock_client
            
            # Create client
            client = BinanceClient(
                api_key="test_key",
                api_secret="test_secret",
                testnet=True
            )
            
            # Verify network error handling
            with pytest.raises(BinanceNetworkError) as exc_info:
                client.connect()
            
            assert "Network error" in str(exc_info.value)
            assert client.is_connected() is False
    
    def test_missing_binance_library(self):
        """Test handling of missing python-binance library."""
        with patch('crypto_trading_bot.core.binance_client.Client', side_effect=ImportError("No module named 'binance'")):
            # Create client
            client = BinanceClient(
                api_key="test_key",
                api_secret="test_secret",
                testnet=True
            )
            
            # Verify import error handling
            with pytest.raises(BinanceClientError) as exc_info:
                client.connect()
            
            assert "python-binance library not available" in str(exc_info.value)
    
    def test_disconnect(self):
        """Test client disconnection."""
        with patch('crypto_trading_bot.core.binance_client.Client') as mock_client_class:
            # Mock successful connection
            mock_client = Mock()
            mock_client.get_account.return_value = {'accountType': 'SPOT'}
            mock_client_class.return_value = mock_client
            
            # Create and connect client
            client = BinanceClient("test_key", "test_secret", testnet=True)
            client.connect()
            
            assert client.is_connected() is True
            
            # Disconnect
            client.disconnect()
            
            assert client.is_connected() is False
    
    def test_context_manager(self):
        """Test client as context manager."""
        with patch('crypto_trading_bot.core.binance_client.Client') as mock_client_class:
            # Mock successful connection
            mock_client = Mock()
            mock_client.get_account.return_value = {'accountType': 'SPOT'}
            mock_client_class.return_value = mock_client
            
            # Use client as context manager
            with BinanceClient("test_key", "test_secret", testnet=True) as client:
                assert client.is_connected() is True
            
            # Verify disconnection after context exit
            assert client.is_connected() is False


class TestBinanceClientRetryLogic:
    """Test retry logic and error handling."""
    
    def test_retry_on_rate_limit(self):
        """Test retry logic for rate limit errors."""
        with patch('crypto_trading_bot.core.binance_client.Client') as mock_client_class:
            # Mock client with rate limit error then success
            mock_client = Mock()
            mock_client.get_account.return_value = {'accountType': 'SPOT'}
            mock_client.get_server_time.side_effect = [
                Exception("rate limit exceeded"),
                {'serverTime': 1234567890}
            ]
            mock_client_class.return_value = mock_client
            
            # Create and connect client
            client = BinanceClient("test_key", "test_secret", testnet=True)
            client.connect()
            
            # Mock time.sleep to speed up test
            with patch('time.sleep'):
                result = client.get_server_time()
            
            # Verify successful result after retry
            assert result == 1234567890
            assert mock_client.get_server_time.call_count == 2
    
    def test_retry_exhaustion_rate_limit(self):
        """Test retry exhaustion for rate limit errors."""
        with patch('crypto_trading_bot.core.binance_client.Client') as mock_client_class:
            # Mock client with persistent rate limit error
            mock_client = Mock()
            mock_client.get_account.return_value = {'accountType': 'SPOT'}
            mock_client.get_server_time.side_effect = Exception("429 rate limit exceeded")
            mock_client_class.return_value = mock_client
            
            # Create and connect client
            client = BinanceClient("test_key", "test_secret", testnet=True)
            client.max_retries = 2  # Reduce retries for faster test
            client.connect()
            
            # Mock time.sleep to speed up test
            with patch('time.sleep'):
                with pytest.raises(BinanceRateLimitError) as exc_info:
                    client.get_server_time()
            
            assert "Rate limit exceeded after 2 retries" in str(exc_info.value)
            assert mock_client.get_server_time.call_count == 3  # Initial + 2 retries
    
    def test_retry_on_network_error(self):
        """Test retry logic for network errors."""
        with patch('crypto_trading_bot.core.binance_client.Client') as mock_client_class:
            # Mock client with network error then success
            mock_client = Mock()
            mock_client.get_account.return_value = {'accountType': 'SPOT'}
            mock_client.get_server_time.side_effect = [
                Exception("network connection failed"),
                {'serverTime': 1234567890}
            ]
            mock_client_class.return_value = mock_client
            
            # Create and connect client
            client = BinanceClient("test_key", "test_secret", testnet=True)
            client.connect()
            
            # Mock time.sleep to speed up test
            with patch('time.sleep'):
                result = client.get_server_time()
            
            # Verify successful result after retry
            assert result == 1234567890
            assert mock_client.get_server_time.call_count == 2
    
    def test_non_retryable_error(self):
        """Test handling of non-retryable errors."""
        with patch('crypto_trading_bot.core.binance_client.Client') as mock_client_class:
            # Mock client with non-retryable error
            mock_client = Mock()
            mock_client.get_account.return_value = {'accountType': 'SPOT'}
            mock_client.get_server_time.side_effect = Exception("Invalid symbol")
            mock_client_class.return_value = mock_client
            
            # Create and connect client
            client = BinanceClient("test_key", "test_secret", testnet=True)
            client.connect()
            
            # Verify immediate failure for non-retryable error
            with pytest.raises(BinanceClientError) as exc_info:
                client.get_server_time()
            
            assert "API error" in str(exc_info.value)
            assert mock_client.get_server_time.call_count == 1  # No retries
    
    def test_operation_without_connection(self):
        """Test operations without established connection."""
        client = BinanceClient("test_key", "test_secret", testnet=True)
        
        # Verify error when not connected
        with pytest.raises(BinanceClientError) as exc_info:
            client.get_server_time()
        
        assert "Client not connected" in str(exc_info.value)


class TestBinanceClientBasicOperations:
    """Test basic client operations."""
    
    def test_get_account_balance(self):
        """Test getting account balance for specific asset."""
        with patch('crypto_trading_bot.core.binance_client.Client') as mock_client_class:
            # Mock client with account info
            mock_client = Mock()
            mock_client.get_account.return_value = {
                'accountType': 'SPOT',
                'balances': [
                    {'asset': 'BTC', 'free': '1.5', 'locked': '0.0'},
                    {'asset': 'USDT', 'free': '1000.0', 'locked': '100.0'},
                    {'asset': 'ETH', 'free': '5.0', 'locked': '0.0'}
                ]
            }
            mock_client_class.return_value = mock_client
            
            # Create and connect client
            client = BinanceClient("test_key", "test_secret", testnet=True)
            client.connect()
            
            # Test getting balances
            btc_balance = client.get_account_balance('BTC')
            usdt_balance = client.get_account_balance('USDT')
            eth_balance = client.get_account_balance('ETH')
            unknown_balance = client.get_account_balance('ADA')
            
            assert btc_balance == 1.5
            assert usdt_balance == 1000.0
            assert eth_balance == 5.0
            assert unknown_balance == 0.0
    
    def test_get_symbol_info(self):
        """Test getting symbol information."""
        with patch('crypto_trading_bot.core.binance_client.Client') as mock_client_class:
            # Mock client with exchange info
            mock_client = Mock()
            mock_client.get_account.return_value = {'accountType': 'SPOT'}
            mock_client.get_exchange_info.return_value = {
                'symbols': [
                    {
                        'symbol': 'BTCUSDT',
                        'status': 'TRADING',
                        'baseAsset': 'BTC',
                        'quoteAsset': 'USDT'
                    },
                    {
                        'symbol': 'ETHUSDT',
                        'status': 'TRADING',
                        'baseAsset': 'ETH',
                        'quoteAsset': 'USDT'
                    }
                ]
            }
            mock_client_class.return_value = mock_client
            
            # Create and connect client
            client = BinanceClient("test_key", "test_secret", testnet=True)
            client.connect()
            
            # Test getting symbol info
            btc_info = client.get_symbol_info('BTCUSDT')
            
            assert btc_info['symbol'] == 'BTCUSDT'
            assert btc_info['baseAsset'] == 'BTC'
            assert btc_info['quoteAsset'] == 'USDT'
            
            # Test non-existent symbol
            with pytest.raises(BinanceClientError) as exc_info:
                client.get_symbol_info('NONEXISTENT')
            
            assert "Symbol NONEXISTENT not found" in str(exc_info.value)