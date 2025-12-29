"""
Binance API client wrapper for the crypto trading bot.

This module provides a wrapper around the python-binance library with
enhanced error handling, retry logic, and connection management.
"""

import time
import random
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta

from crypto_trading_bot.utils.logger import get_logger


class BinanceClientError(Exception):
    """Base exception for Binance client errors."""
    pass


class BinanceAuthenticationError(BinanceClientError):
    """Exception raised for authentication failures."""
    pass


class BinanceRateLimitError(BinanceClientError):
    """Exception raised when rate limits are exceeded."""
    pass


class BinanceNetworkError(BinanceClientError):
    """Exception raised for network connectivity issues."""
    pass


class BinanceClient:
    """
    Wrapper around python-binance client with enhanced error handling.
    
    Provides connection management, retry logic, and error handling
    for interacting with the Binance API.
    """
    
    def __init__(self, api_key: str, api_secret: str, testnet: bool = True):
        """
        Initialize the Binance client.
        
        Args:
            api_key: Binance API key
            api_secret: Binance API secret
            testnet: Whether to use testnet (default: True for safety)
        """
        self.api_key = api_key
        self.api_secret = api_secret
        self.testnet = testnet
        self.logger = get_logger(__name__)
        
        # Connection state
        self._client = None
        self._authenticated = False
        self._last_request_time = 0
        self._request_count = 0
        
        # Rate limiting
        self._rate_limit_reset_time = 0
        self._rate_limit_remaining = 1200  # Default Binance limit
        
        # Retry configuration
        self.max_retries = 3
        self.base_delay = 1.0
        self.max_delay = 60.0
        self.backoff_multiplier = 2.0
        
        self.logger.info(f"Initializing Binance client (testnet: {testnet})")
    
    def connect(self) -> bool:
        """
        Establish connection to Binance API and authenticate.
        
        Returns:
            True if connection and authentication successful
            
        Raises:
            BinanceAuthenticationError: If authentication fails
            BinanceNetworkError: If connection fails
        """
        try:
            # Import here to handle missing dependency gracefully
            try:
                from binance.client import Client
                from binance.exceptions import BinanceAPIException, BinanceRequestException
            except ImportError:
                self.logger.error("python-binance library not installed. Please install it with: pip install python-binance")
                raise BinanceClientError("python-binance library not available")
            
            self.logger.info("Connecting to Binance API...")
            
            # Create client instance
            if self.testnet:
                self._client = Client(
                    api_key=self.api_key,
                    api_secret=self.api_secret,
                    testnet=True
                )
                self.logger.info("Connected to Binance Testnet")
            else:
                self._client = Client(
                    api_key=self.api_key,
                    api_secret=self.api_secret
                )
                self.logger.warning("Connected to Binance LIVE trading - USE WITH CAUTION!")
            
            # Test authentication by getting account info
            account_info = self._client.get_account()
            self._authenticated = True
            
            self.logger.info("Binance API authentication successful")
            self.logger.info(f"Account status: {account_info.get('accountType', 'Unknown')}")
            
            return True
            
        except Exception as e:
            if "Invalid API-key" in str(e) or "Signature for this request" in str(e):
                raise BinanceAuthenticationError(f"Authentication failed: {e}")
            elif "Network" in str(e) or "Connection" in str(e):
                raise BinanceNetworkError(f"Network error: {e}")
            else:
                raise BinanceClientError(f"Connection failed: {e}")
    
    def is_connected(self) -> bool:
        """
        Check if client is connected and authenticated.
        
        Returns:
            True if connected and authenticated
        """
        return self._client is not None and self._authenticated
    
    def disconnect(self) -> None:
        """Disconnect from Binance API."""
        if self._client:
            self.logger.info("Disconnecting from Binance API")
            self._client = None
            self._authenticated = False
    
    def _execute_with_retry(self, func, *args, **kwargs) -> Any:
        """
        Execute a function with exponential backoff retry logic.
        
        Args:
            func: Function to execute
            *args: Function arguments
            **kwargs: Function keyword arguments
            
        Returns:
            Function result
            
        Raises:
            BinanceClientError: If all retries fail
        """
        if not self.is_connected():
            raise BinanceClientError("Client not connected. Call connect() first.")
        
        last_exception = None
        delay = self.base_delay
        
        for attempt in range(self.max_retries + 1):
            try:
                # Rate limiting check
                self._check_rate_limit()
                
                # Execute the function
                result = func(*args, **kwargs)
                
                # Update request tracking
                self._last_request_time = time.time()
                self._request_count += 1
                
                return result
                
            except Exception as e:
                last_exception = e
                
                # Handle different types of errors
                if "rate limit" in str(e).lower() or "429" in str(e):
                    self.logger.warning(f"Rate limit exceeded, attempt {attempt + 1}/{self.max_retries + 1}")
                    if attempt < self.max_retries:
                        # Exponential backoff with jitter for rate limits
                        jitter = random.uniform(0.1, 0.5)
                        sleep_time = min(delay + jitter, self.max_delay)
                        self.logger.info(f"Waiting {sleep_time:.2f} seconds before retry...")
                        time.sleep(sleep_time)
                        delay *= self.backoff_multiplier
                        continue
                    else:
                        raise BinanceRateLimitError(f"Rate limit exceeded after {self.max_retries} retries")
                
                elif "network" in str(e).lower() or "connection" in str(e).lower():
                    self.logger.warning(f"Network error, attempt {attempt + 1}/{self.max_retries + 1}: {e}")
                    if attempt < self.max_retries:
                        sleep_time = min(delay, self.max_delay)
                        self.logger.info(f"Waiting {sleep_time:.2f} seconds before retry...")
                        time.sleep(sleep_time)
                        delay *= self.backoff_multiplier
                        continue
                    else:
                        raise BinanceNetworkError(f"Network error after {self.max_retries} retries: {e}")
                
                else:
                    # Non-retryable error
                    self.logger.error(f"Non-retryable error: {e}")
                    raise BinanceClientError(f"API error: {e}")
        
        # If we get here, all retries failed
        raise BinanceClientError(f"All retries failed. Last error: {last_exception}")
    
    def _check_rate_limit(self) -> None:
        """Check and enforce rate limiting."""
        current_time = time.time()
        
        # Simple rate limiting: ensure minimum time between requests
        time_since_last_request = current_time - self._last_request_time
        min_interval = 0.1  # 100ms minimum between requests
        
        if time_since_last_request < min_interval:
            sleep_time = min_interval - time_since_last_request
            time.sleep(sleep_time)
    
    def get_server_time(self) -> int:
        """
        Get Binance server time.
        
        Returns:
            Server time as timestamp
        """
        def _get_time():
            return self._client.get_server_time()
        
        result = self._execute_with_retry(_get_time)
        return result['serverTime']
    
    def get_account_info(self) -> Dict[str, Any]:
        """
        Get account information.
        
        Returns:
            Account information dictionary
        """
        def _get_account():
            return self._client.get_account()
        
        return self._execute_with_retry(_get_account)
    
    def get_symbol_info(self, symbol: str) -> Dict[str, Any]:
        """
        Get symbol information.
        
        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            
        Returns:
            Symbol information dictionary
        """
        def _get_symbol_info():
            exchange_info = self._client.get_exchange_info()
            for symbol_info in exchange_info['symbols']:
                if symbol_info['symbol'] == symbol:
                    return symbol_info
            raise BinanceClientError(f"Symbol {symbol} not found")
        
        return self._execute_with_retry(_get_symbol_info)
    
    def get_klines(self, symbol: str, interval: str, limit: int = 500, start_time: Optional[int] = None, end_time: Optional[int] = None) -> List[List]:
        """
        Get candlestick data (klines).
        
        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            interval: Kline interval (e.g., '1h')
            limit: Number of klines to retrieve (max 1000)
            start_time: Start time as timestamp (optional)
            end_time: End time as timestamp (optional)
            
        Returns:
            List of kline data
        """
        def _get_klines():
            return self._client.get_klines(
                symbol=symbol,
                interval=interval,
                limit=limit,
                startTime=start_time,
                endTime=end_time
            )
        
        return self._execute_with_retry(_get_klines)
    
    def get_ticker_price(self, symbol: str) -> Dict[str, Any]:
        """
        Get current price for a symbol.
        
        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            
        Returns:
            Price information dictionary
        """
        def _get_ticker():
            return self._client.get_symbol_ticker(symbol=symbol)
        
        return self._execute_with_retry(_get_ticker)
    
    def place_order(self, symbol: str, side: str, order_type: str, quantity: float, price: Optional[float] = None, **kwargs) -> Dict[str, Any]:
        """
        Place an order.
        
        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            side: Order side ('BUY' or 'SELL')
            order_type: Order type ('MARKET', 'LIMIT', etc.)
            quantity: Order quantity
            price: Order price (required for LIMIT orders)
            **kwargs: Additional order parameters
            
        Returns:
            Order response dictionary
        """
        def _place_order():
            order_params = {
                'symbol': symbol,
                'side': side,
                'type': order_type,
                'quantity': quantity,
                **kwargs
            }
            
            if price is not None:
                order_params['price'] = price
            
            if self.testnet:
                return self._client.create_test_order(**order_params)
            else:
                return self._client.create_order(**order_params)
        
        return self._execute_with_retry(_place_order)
    
    def get_order_status(self, symbol: str, order_id: int) -> Dict[str, Any]:
        """
        Get order status.
        
        Args:
            symbol: Trading pair symbol
            order_id: Order ID
            
        Returns:
            Order status dictionary
        """
        def _get_order():
            return self._client.get_order(symbol=symbol, orderId=order_id)
        
        return self._execute_with_retry(_get_order)
    
    def cancel_order(self, symbol: str, order_id: int) -> Dict[str, Any]:
        """
        Cancel an order.
        
        Args:
            symbol: Trading pair symbol
            order_id: Order ID
            
        Returns:
            Cancellation response dictionary
        """
        def _cancel_order():
            return self._client.cancel_order(symbol=symbol, orderId=order_id)
        
        return self._execute_with_retry(_cancel_order)
    
    def get_account_balance(self, asset: str) -> float:
        """
        Get account balance for a specific asset.
        
        Args:
            asset: Asset symbol (e.g., 'BTC', 'USDT')
            
        Returns:
            Available balance as float
        """
        account_info = self.get_account_info()
        
        for balance in account_info['balances']:
            if balance['asset'] == asset:
                return float(balance['free'])
        
        return 0.0
    
    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()