"""
Market data collection and management for the crypto trading bot.

This module handles fetching, validating, and maintaining market data
from the Binance API with rolling buffer management.
"""

import time
from collections import deque
from datetime import datetime, timedelta
from typing import List, Optional, Deque, Dict, Any

from crypto_trading_bot.core.binance_client import BinanceClient, BinanceClientError
from crypto_trading_bot.models.market_data import Kline
from crypto_trading_bot.utils.logger import get_logger


class MarketDataError(Exception):
    """Base exception for market data errors."""
    pass


class MarketDataValidationError(MarketDataError):
    """Exception raised for data validation failures."""
    pass


class MarketDataCollector:
    """
    Market data collector for fetching and managing candlestick data.
    
    Handles fetching 1-hour candlestick data from Binance, validates data integrity,
    and maintains a rolling buffer for moving average calculations.
    """
    
    def __init__(self, api_client: BinanceClient, symbol: str, buffer_size: int = 200):
        """
        Initialize the market data collector.
        
        Args:
            api_client: Binance API client instance
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            buffer_size: Size of the rolling buffer for historical data
        """
        self.api_client = api_client
        self.symbol = symbol.upper()
        self.buffer_size = buffer_size
        self.logger = get_logger(__name__)
        
        # Rolling buffer for kline data
        self._kline_buffer: Deque[Kline] = deque(maxlen=buffer_size)
        
        # Data validation settings
        self.max_price_change_percent = 50.0  # Maximum allowed price change between candles
        self.min_volume_threshold = 0.0       # Minimum volume threshold
        
        # Statistics
        self._total_fetched = 0
        self._total_invalid = 0
        self._last_fetch_time: Optional[datetime] = None
        
        self.logger.info(f"Initialized MarketDataCollector for {symbol} with buffer size {buffer_size}")
    
    def fetch_klines(self, interval: str = "1h", limit: int = 500, start_time: Optional[int] = None, end_time: Optional[int] = None) -> List[Kline]:
        """
        Fetch candlestick data from Binance API.
        
        Args:
            interval: Kline interval (default: '1h')
            limit: Number of klines to fetch (max 1000)
            start_time: Start time as timestamp (optional)
            end_time: End time as timestamp (optional)
            
        Returns:
            List of validated Kline objects
            
        Raises:
            MarketDataError: If fetching fails
            MarketDataValidationError: If data validation fails
        """
        try:
            self.logger.debug(f"Fetching {limit} klines for {self.symbol} with interval {interval}")
            
            # Fetch raw data from Binance
            raw_klines = self.api_client.get_klines(
                symbol=self.symbol,
                interval=interval,
                limit=limit,
                start_time=start_time,
                end_time=end_time
            )
            
            if not raw_klines:
                self.logger.debug(f"No raw klines received from Binance")
                raise MarketDataError(f"No kline data received for {self.symbol}")
            
            # Convert and validate klines
            klines = []
            for raw_kline in raw_klines:
                try:
                    kline = Kline.from_binance_data(raw_kline)
                    klines.append(kline)
                except (ValueError, IndexError) as e:
                    self.logger.warning(f"Invalid kline data skipped: {e}")
                    self._total_invalid += 1
                    continue
            
            if not klines:
                raise MarketDataValidationError("All fetched klines were invalid")
            
            # Validate data integrity
            try:
                self.validate_data(klines)
            except MarketDataValidationError:
                raise
            except Exception as e:
                self.logger.error(f"Error validating data: {e}")
                raise MarketDataValidationError(f"Data validation failed: {e}")
            
            self._total_fetched += len(klines)
            self._last_fetch_time = datetime.now()
            
            self.logger.info(f"Successfully fetched {len(klines)} valid klines for {self.symbol}")
            return klines
            
        except (MarketDataError, MarketDataValidationError):
            # Re-raise our own exceptions without wrapping
            raise
        except BinanceClientError as e:
            self.logger.debug(f"BinanceClientError from get_klines: {e}")
            raise MarketDataError(f"Failed to fetch klines: {e}")
    
    def get_current_price(self, symbol: Optional[str] = None) -> float:
        """
        Get current price for the symbol.
        
        Args:
            symbol: Symbol to get price for (uses instance symbol if None)
            
        Returns:
            Current price as float
            
        Raises:
            MarketDataError: If price fetching fails
        """
        try:
            target_symbol = symbol or self.symbol
            ticker = self.api_client.get_ticker_price(target_symbol)
            price = float(ticker['price'])
            
            if price <= 0:
                raise MarketDataValidationError(f"Invalid price received: {price}")
            
            return price
            
        except BinanceClientError as e:
            raise MarketDataError(f"Failed to get current price: {e}")
        except (ValueError, KeyError) as e:
            raise MarketDataValidationError(f"Invalid price data: {e}")
    
    def validate_data(self, klines: List[Kline]) -> bool:
        """
        Validate data integrity of klines.
        
        Args:
            klines: List of klines to validate
            
        Returns:
            True if data is valid
            
        Raises:
            MarketDataValidationError: If validation fails
        """
        if not klines:
            raise MarketDataValidationError("Empty klines list")
        
        errors = []
        
        # Check chronological order
        for i in range(1, len(klines)):
            if klines[i].open_time <= klines[i-1].open_time:
                errors.append(f"Klines not in chronological order at index {i}")
        
        # Check for reasonable price changes
        for i in range(1, len(klines)):
            prev_close = klines[i-1].close_price
            curr_open = klines[i].open_price
            
            price_change_percent = abs(curr_open - prev_close) / prev_close * 100
            if price_change_percent > self.max_price_change_percent:
                errors.append(f"Excessive price change ({price_change_percent:.2f}%) at index {i}")
        
        # Check for minimum volume
        for i, kline in enumerate(klines):
            if kline.volume < self.min_volume_threshold:
                self.logger.warning(f"Low volume ({kline.volume}) at index {i}")
        
        # Check for gaps in time series (for 1h interval)
        if len(klines) > 1:
            expected_interval_ms = 3600000  # 1 hour in milliseconds
            for i in range(1, len(klines)):
                time_diff = klines[i].open_time - klines[i-1].open_time
                if abs(time_diff - expected_interval_ms) > 60000:  # Allow 1 minute tolerance
                    self.logger.warning(f"Time gap detected: {time_diff}ms between indices {i-1} and {i}")
        
        if errors:
            raise MarketDataValidationError(f"Data validation failed: {'; '.join(errors)}")
        
        return True
    
    def maintain_buffer(self, new_data: List[Kline]) -> None:
        """
        Add new data to the rolling buffer.
        
        Args:
            new_data: List of new klines to add
        """
        if not new_data:
            return
        
        # Validate new data
        self.validate_data(new_data)
        
        # Add to buffer (deque automatically maintains max size)
        for kline in new_data:
            self._kline_buffer.append(kline)
        
        self.logger.debug(f"Added {len(new_data)} klines to buffer. Buffer size: {len(self._kline_buffer)}")
    
    def get_buffer_data(self) -> List[Kline]:
        """
        Get all data from the rolling buffer.
        
        Returns:
            List of klines in chronological order
        """
        return list(self._kline_buffer)
    
    def get_latest_kline(self) -> Optional[Kline]:
        """
        Get the most recent kline from the buffer.
        
        Returns:
            Latest kline or None if buffer is empty
        """
        return self._kline_buffer[-1] if self._kline_buffer else None
    
    def get_close_prices(self, count: Optional[int] = None) -> List[float]:
        """
        Get close prices from the buffer.
        
        Args:
            count: Number of recent prices to return (all if None)
            
        Returns:
            List of close prices in chronological order
        """
        if not self._kline_buffer:
            return []
        
        prices = [kline.close_price for kline in self._kline_buffer]
        
        if count is not None and count > 0:
            return prices[-count:]
        
        return prices
    
    def get_buffer_size(self) -> int:
        """
        Get current buffer size.
        
        Returns:
            Number of klines in buffer
        """
        return len(self._kline_buffer)
    
    def is_buffer_full(self) -> bool:
        """
        Check if buffer has reached maximum capacity.
        
        Returns:
            True if buffer is at maximum size
        """
        return len(self._kline_buffer) >= self.buffer_size
    
    def clear_buffer(self) -> None:
        """Clear all data from the buffer."""
        self._kline_buffer.clear()
        self.logger.info("Market data buffer cleared")
    
    def initialize_buffer(self, interval: str = "1h") -> None:
        """
        Initialize buffer with historical data.
        
        Args:
            interval: Kline interval to fetch
            
        Raises:
            MarketDataError: If initialization fails
        """
        try:
            self.logger.info(f"Initializing buffer with {self.buffer_size} historical klines")
            
            # Fetch historical data
            klines = self.fetch_klines(interval=interval, limit=self.buffer_size)
            
            # Clear existing buffer and add new data
            self.clear_buffer()
            self.maintain_buffer(klines)
            
            self.logger.info(f"Buffer initialized with {len(self._kline_buffer)} klines")
            
        except Exception as e:
            raise MarketDataError(f"Failed to initialize buffer: {e}")
    
    def update_buffer(self, interval: str = "1h", max_new_klines: int = 10) -> int:
        """
        Update buffer with latest data.
        
        Args:
            interval: Kline interval to fetch
            max_new_klines: Maximum number of new klines to fetch
            
        Returns:
            Number of new klines added (0 if no new data available)
        """
        try:
            if not self._kline_buffer:
                # Buffer is empty, initialize it
                self.initialize_buffer(interval)
                return len(self._kline_buffer)
            
            # Get the latest kline timestamp
            latest_kline = self.get_latest_kline()
            if not latest_kline:
                raise MarketDataError("No latest kline available")
            
            # Fetch new data since the latest kline
            start_time = latest_kline.close_time + 1  # Start after the last kline
            
            try:
                new_klines = self.fetch_klines(
                    interval=interval,
                    limit=max_new_klines,
                    start_time=start_time
                )
            except MarketDataError as e:
                # No new klines available yet (current candle not closed)
                error_msg = str(e)
                self.logger.debug(f"MarketDataError in update_buffer: {error_msg}")
                if "No kline data received" in error_msg:
                    self.logger.debug("No new klines available yet (current candle not closed)")
                    return 0
                self.logger.debug(f"Re-raising MarketDataError: {error_msg}")
                raise
            
            # Filter out any duplicate klines
            filtered_klines = []
            for kline in new_klines:
                if kline.open_time > latest_kline.open_time:
                    filtered_klines.append(kline)
            
            if filtered_klines:
                self.maintain_buffer(filtered_klines)
                self.logger.info(f"Updated buffer with {len(filtered_klines)} new klines")
            else:
                self.logger.debug("No new klines to add")
            
            return len(filtered_klines)
            
        except MarketDataError:
            raise
        except Exception as e:
            self.logger.error(f"Unexpected error in update_buffer: {e}")
            # Return 0 instead of raising - we have existing data
            return 0
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        Get collector statistics.
        
        Returns:
            Dictionary with statistics
        """
        return {
            'symbol': self.symbol,
            'buffer_size': len(self._kline_buffer),
            'buffer_capacity': self.buffer_size,
            'total_fetched': self._total_fetched,
            'total_invalid': self._total_invalid,
            'last_fetch_time': self._last_fetch_time.isoformat() if self._last_fetch_time else None,
            'latest_kline_time': self.get_latest_kline().open_time if self.get_latest_kline() else None
        }