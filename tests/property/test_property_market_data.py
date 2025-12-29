"""
Property-based tests for market data collection and validation.

Tests market data integrity properties and buffer management
using Hypothesis for comprehensive input coverage.
"""

import pytest
from unittest.mock import Mock, patch
from datetime import datetime, timedelta
from typing import List

from hypothesis import given, settings, strategies as st, assume

from crypto_trading_bot.models.market_data import Kline, SignalType, Signal
from crypto_trading_bot.core.market_data_collector import MarketDataCollector, MarketDataValidationError
from crypto_trading_bot.core.binance_client import BinanceClient


# Hypothesis strategies for generating test data
@st.composite
def valid_kline_strategy(draw):
    """Generate valid kline data."""
    # Generate base timestamp
    base_time = draw(st.integers(min_value=1600000000000, max_value=1700000000000))  # 2020-2023 range
    
    # Generate prices (ensure high >= max(open, close) and low <= min(open, close))
    open_price = draw(st.floats(min_value=0.01, max_value=100000.0))
    close_price = draw(st.floats(min_value=0.01, max_value=100000.0))
    
    high_price = draw(st.floats(min_value=max(open_price, close_price), max_value=max(open_price, close_price) * 1.1))
    low_price = draw(st.floats(min_value=min(open_price, close_price) * 0.9, max_value=min(open_price, close_price)))
    
    volume = draw(st.floats(min_value=0.0, max_value=1000000.0))
    quote_volume = draw(st.floats(min_value=0.0, max_value=1000000.0))
    trades = draw(st.integers(min_value=0, max_value=10000))
    
    return Kline(
        open_time=base_time,
        open_price=open_price,
        high_price=high_price,
        low_price=low_price,
        close_price=close_price,
        volume=volume,
        close_time=base_time + 3600000,  # 1 hour later
        quote_asset_volume=quote_volume,
        number_of_trades=trades
    )


@st.composite
def chronological_klines_strategy(draw, min_size=1, max_size=50):
    """Generate chronologically ordered klines."""
    size = draw(st.integers(min_value=min_size, max_value=max_size))
    
    # Start with a base time
    base_time = draw(st.integers(min_value=1600000000000, max_value=1700000000000))
    
    klines = []
    current_time = base_time
    
    for i in range(size):
        # Generate price that doesn't change too dramatically
        if i == 0:
            base_price = draw(st.floats(min_value=1.0, max_value=1000.0))
        else:
            # Price change within reasonable bounds
            price_change = draw(st.floats(min_value=-0.1, max_value=0.1))
            base_price = max(0.01, klines[-1].close_price * (1 + price_change))
        
        open_price = base_price
        close_price = draw(st.floats(min_value=base_price * 0.95, max_value=base_price * 1.05))
        high_price = draw(st.floats(min_value=max(open_price, close_price), max_value=max(open_price, close_price) * 1.02))
        low_price = draw(st.floats(min_value=min(open_price, close_price) * 0.98, max_value=min(open_price, close_price)))
        
        volume = draw(st.floats(min_value=0.0, max_value=10000.0))
        quote_volume = draw(st.floats(min_value=0.0, max_value=100000.0))
        trades = draw(st.integers(min_value=0, max_value=1000))
        
        kline = Kline(
            open_time=current_time,
            open_price=open_price,
            high_price=high_price,
            low_price=low_price,
            close_price=close_price,
            volume=volume,
            close_time=current_time + 3600000,  # 1 hour later
            quote_asset_volume=quote_volume,
            number_of_trades=trades
        )
        
        klines.append(kline)
        current_time += 3600000  # Move to next hour
    
    return klines


@st.composite
def binance_raw_kline_strategy(draw):
    """Generate raw kline data as it comes from Binance API."""
    base_time = draw(st.integers(min_value=1600000000000, max_value=1700000000000))
    
    open_price = draw(st.floats(min_value=0.01, max_value=100000.0))
    close_price = draw(st.floats(min_value=0.01, max_value=100000.0))
    high_price = draw(st.floats(min_value=max(open_price, close_price), max_value=max(open_price, close_price) * 1.1))
    low_price = draw(st.floats(min_value=min(open_price, close_price) * 0.9, max_value=min(open_price, close_price)))
    
    volume = draw(st.floats(min_value=0.0, max_value=1000000.0))
    quote_volume = draw(st.floats(min_value=0.0, max_value=1000000.0))
    trades = draw(st.integers(min_value=0, max_value=10000))
    
    # Return as list (Binance API format)
    return [
        base_time,                    # Open time
        str(open_price),             # Open price
        str(high_price),             # High price
        str(low_price),              # Low price
        str(close_price),            # Close price
        str(volume),                 # Volume
        base_time + 3600000,         # Close time
        str(quote_volume),           # Quote asset volume
        trades,                      # Number of trades
        "0",                         # Taker buy base asset volume
        "0",                         # Taker buy quote asset volume
        "0"                          # Ignore
    ]


class TestMarketDataIntegrity:
    """Test market data integrity properties."""
    
    # Feature: crypto-trading-bot, Property 1: Market Data Integrity
    @given(trading_pair=st.sampled_from(['BTCUSDT', 'ETHUSDT', 'ADAUSDT']),
           raw_klines=st.lists(binance_raw_kline_strategy(), min_size=1, max_size=20))
    @settings(max_examples=100, deadline=None)
    def test_fetched_market_data_integrity(self, trading_pair: str, raw_klines: List[List]):
        """
        Test that fetched market data contains valid OHLCV values and proper timestamps.
        
        Property 1: Market Data Integrity
        For any requested trading pair and timeframe, the fetched market data should 
        contain valid OHLCV values, proper timestamps, and maintain chronological order.
        """
        # Mock Binance client
        mock_client = Mock(spec=BinanceClient)
        mock_client.get_klines.return_value = raw_klines
        
        # Create market data collector
        collector = MarketDataCollector(mock_client, trading_pair, buffer_size=100)
        
        # Fetch and validate data
        klines = collector.fetch_klines(interval="1h", limit=len(raw_klines))
        
        # Verify data integrity
        assert len(klines) > 0, "Should return at least one kline"
        
        for kline in klines:
            # Verify all prices are positive
            assert kline.open_price > 0, "Open price must be positive"
            assert kline.high_price > 0, "High price must be positive"
            assert kline.low_price > 0, "Low price must be positive"
            assert kline.close_price > 0, "Close price must be positive"
            
            # Verify price relationships
            assert kline.high_price >= max(kline.open_price, kline.close_price), "High must be >= max(open, close)"
            assert kline.low_price <= min(kline.open_price, kline.close_price), "Low must be <= min(open, close)"
            
            # Verify timestamps
            assert kline.open_time < kline.close_time, "Open time must be before close time"
            assert kline.close_time - kline.open_time > 0, "Time interval must be positive"
            
            # Verify volume is non-negative
            assert kline.volume >= 0, "Volume must be non-negative"
            assert kline.quote_asset_volume >= 0, "Quote volume must be non-negative"
            assert kline.number_of_trades >= 0, "Number of trades must be non-negative"
        
        # Verify chronological order
        for i in range(1, len(klines)):
            assert klines[i].open_time > klines[i-1].open_time, "Klines must be in chronological order"
    
    # Feature: crypto-trading-bot, Property 1: Market Data Integrity
    @given(klines=chronological_klines_strategy(min_size=2, max_size=10))
    @settings(max_examples=50, deadline=None)
    def test_data_validation_maintains_chronological_order(self, klines: List[Kline]):
        """
        Test that data validation ensures chronological order is maintained.
        
        Property 1: Market Data Integrity
        For any market data sequence, validation should ensure timestamps 
        maintain chronological order.
        """
        # Mock Binance client
        mock_client = Mock(spec=BinanceClient)
        
        # Create market data collector
        collector = MarketDataCollector(mock_client, "BTCUSDT", buffer_size=100)
        
        # Test validation with chronologically ordered data
        result = collector.validate_data(klines)
        assert result is True, "Chronologically ordered data should pass validation"
        
        # Test validation with reversed data (should fail)
        reversed_klines = list(reversed(klines))
        if len(reversed_klines) > 1:
            with pytest.raises(MarketDataValidationError) as exc_info:
                collector.validate_data(reversed_klines)
            assert "chronological order" in str(exc_info.value).lower()
    
    # Feature: crypto-trading-bot, Property 1: Market Data Integrity
    @given(klines=chronological_klines_strategy(min_size=1, max_size=20))
    @settings(max_examples=50, deadline=None)
    def test_invalid_data_points_are_skipped_gracefully(self, klines: List[Kline]):
        """
        Test that invalid data points are skipped and processing continues.
        
        Property 1: Market Data Integrity
        For any market data with invalid points, the system should skip 
        invalid data and continue processing valid data.
        """
        # Mock Binance client with mix of valid and invalid data
        valid_raw_klines = []
        invalid_raw_klines = []
        
        # Convert valid klines to raw format
        for kline in klines:
            valid_raw_klines.append([
                kline.open_time, str(kline.open_price), str(kline.high_price),
                str(kline.low_price), str(kline.close_price), str(kline.volume),
                kline.close_time, str(kline.quote_asset_volume), kline.number_of_trades
            ])
        
        # Add some invalid raw klines
        invalid_raw_klines.extend([
            [1234567890, "invalid_price", "100", "90", "95", "1000", 1234567890 + 3600000, "5000", 10],  # Invalid price
            [1234567890, "100", "90", "110", "95", "1000", 1234567890 + 3600000, "5000", 10],  # High < close
            [],  # Empty data
            [1234567890],  # Insufficient fields
        ])
        
        # Mix valid and invalid data
        mixed_raw_klines = valid_raw_klines + invalid_raw_klines
        
        mock_client = Mock(spec=BinanceClient)
        mock_client.get_klines.return_value = mixed_raw_klines
        
        # Create market data collector
        collector = MarketDataCollector(mock_client, "BTCUSDT", buffer_size=100)
        
        # Fetch data (should skip invalid and return valid)
        result_klines = collector.fetch_klines(interval="1h", limit=len(mixed_raw_klines))
        
        # Should return only valid klines
        assert len(result_klines) == len(valid_raw_klines), "Should return only valid klines"
        assert collector._total_invalid > 0, "Should track invalid data points"
        
        # All returned klines should be valid
        for kline in result_klines:
            assert kline.open_price > 0
            assert kline.high_price >= max(kline.open_price, kline.close_price)
            assert kline.low_price <= min(kline.open_price, kline.close_price)


class TestMarketDataBufferManagement:
    """Test market data buffer management properties."""
    
    # Feature: crypto-trading-bot, Property 2: Buffer Management Invariant
    @given(buffer_size=st.integers(min_value=10, max_value=200),
           klines_batches=st.lists(
               chronological_klines_strategy(min_size=1, max_size=20),
               min_size=1, max_size=5
           ))
    @settings(max_examples=50, deadline=None)
    def test_buffer_never_exceeds_maximum_size(self, buffer_size: int, klines_batches: List[List[Kline]]):
        """
        Test that rolling buffer never exceeds maximum size.
        
        Property 2: Buffer Management Invariant
        For any sequence of market data additions, the rolling buffer should 
        never exceed the maximum size and should always contain the most recent data points.
        """
        # Mock Binance client
        mock_client = Mock(spec=BinanceClient)
        
        # Create market data collector with specified buffer size
        collector = MarketDataCollector(mock_client, "BTCUSDT", buffer_size=buffer_size)
        
        total_added = 0
        
        # Add multiple batches of klines
        for batch in klines_batches:
            # Ensure chronological order across batches
            if collector.get_buffer_size() > 0:
                last_kline = collector.get_latest_kline()
                # Adjust timestamps to maintain chronological order
                time_offset = last_kline.close_time + 3600000 - batch[0].open_time
                for kline in batch:
                    kline.open_time += time_offset
                    kline.close_time += time_offset
            
            collector.maintain_buffer(batch)
            total_added += len(batch)
            
            # Verify buffer size constraint
            current_size = collector.get_buffer_size()
            assert current_size <= buffer_size, f"Buffer size ({current_size}) exceeds maximum ({buffer_size})"
            
            # Verify buffer contains most recent data
            if total_added <= buffer_size:
                assert current_size == total_added, "Buffer should contain all data when under capacity"
            else:
                assert current_size == buffer_size, "Buffer should be at maximum capacity"
        
        # Verify final state
        final_buffer = collector.get_buffer_data()
        assert len(final_buffer) <= buffer_size, "Final buffer size should not exceed maximum"
        
        # If we added more data than buffer size, verify we have the most recent data
        if total_added > buffer_size:
            assert len(final_buffer) == buffer_size, "Buffer should be full"
            
            # Verify chronological order in buffer
            for i in range(1, len(final_buffer)):
                assert final_buffer[i].open_time > final_buffer[i-1].open_time, "Buffer should maintain chronological order"
    
    # Feature: crypto-trading-bot, Property 2: Buffer Management Invariant
    @given(buffer_size=st.integers(min_value=5, max_value=50),
           initial_klines=chronological_klines_strategy(min_size=1, max_size=30),
           additional_klines=chronological_klines_strategy(min_size=1, max_size=20))
    @settings(max_examples=50, deadline=None)
    def test_buffer_maintains_most_recent_data(self, buffer_size: int, initial_klines: List[Kline], additional_klines: List[Kline]):
        """
        Test that buffer always contains the most recent data points.
        
        Property 2: Buffer Management Invariant
        For any sequence of data additions, the buffer should always contain 
        the most recent data points when at capacity.
        """
        # Mock Binance client
        mock_client = Mock(spec=BinanceClient)
        
        # Create market data collector
        collector = MarketDataCollector(mock_client, "BTCUSDT", buffer_size=buffer_size)
        
        # Add initial data
        collector.maintain_buffer(initial_klines)
        
        # Adjust additional klines to be chronologically after initial klines
        if initial_klines and additional_klines:
            last_time = initial_klines[-1].close_time
            time_offset = last_time + 3600000 - additional_klines[0].open_time
            
            for kline in additional_klines:
                kline.open_time += time_offset
                kline.close_time += time_offset
        
        # Add additional data
        collector.maintain_buffer(additional_klines)
        
        # Get final buffer state
        buffer_data = collector.get_buffer_data()
        
        # Verify buffer properties
        assert len(buffer_data) <= buffer_size, "Buffer should not exceed maximum size"
        
        if len(buffer_data) > 1:
            # Verify chronological order
            for i in range(1, len(buffer_data)):
                assert buffer_data[i].open_time > buffer_data[i-1].open_time, "Buffer should maintain chronological order"
        
        # If we have more data than buffer capacity, verify we kept the most recent
        all_klines = initial_klines + additional_klines
        if len(all_klines) > buffer_size:
            expected_recent_klines = all_klines[-buffer_size:]
            
            # Compare timestamps to verify we have the most recent data
            assert len(buffer_data) == buffer_size, "Buffer should be at capacity"
            
            for i, kline in enumerate(buffer_data):
                expected_kline = expected_recent_klines[i]
                assert kline.open_time == expected_kline.open_time, "Buffer should contain most recent data"


class TestMarketDataHelperMethods:
    """Test market data collector helper methods."""
    
    @given(klines=chronological_klines_strategy(min_size=5, max_size=20))
    @settings(max_examples=30, deadline=None)
    def test_get_close_prices_returns_correct_values(self, klines: List[Kline]):
        """Test that get_close_prices returns correct price values."""
        # Mock Binance client
        mock_client = Mock(spec=BinanceClient)
        
        # Create collector and add data
        collector = MarketDataCollector(mock_client, "BTCUSDT", buffer_size=100)
        collector.maintain_buffer(klines)
        
        # Test getting all close prices
        all_prices = collector.get_close_prices()
        expected_prices = [kline.close_price for kline in klines]
        
        assert len(all_prices) == len(expected_prices), "Should return all close prices"
        assert all_prices == expected_prices, "Close prices should match kline data"
        
        # Test getting limited number of prices
        if len(klines) > 3:
            recent_prices = collector.get_close_prices(count=3)
            expected_recent = expected_prices[-3:]
            
            assert len(recent_prices) == 3, "Should return requested number of prices"
            assert recent_prices == expected_recent, "Should return most recent prices"
    
    @given(klines=chronological_klines_strategy(min_size=1, max_size=10))
    @settings(max_examples=30, deadline=None)
    def test_get_latest_kline_returns_most_recent(self, klines: List[Kline]):
        """Test that get_latest_kline returns the most recent kline."""
        # Mock Binance client
        mock_client = Mock(spec=BinanceClient)
        
        # Create collector and add data
        collector = MarketDataCollector(mock_client, "BTCUSDT", buffer_size=100)
        collector.maintain_buffer(klines)
        
        # Get latest kline
        latest = collector.get_latest_kline()
        
        assert latest is not None, "Should return a kline when buffer has data"
        assert latest.open_time == klines[-1].open_time, "Should return the most recent kline"
        assert latest.close_price == klines[-1].close_price, "Latest kline should match expected data"