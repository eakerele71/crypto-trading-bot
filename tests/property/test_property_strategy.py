"""
Property-based tests for the moving average strategy engine.

These tests verify universal properties of the strategy implementation
using the Hypothesis library for comprehensive input coverage.
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import List, Tuple
from hypothesis import given, strategies as st, settings, assume, HealthCheck

from crypto_trading_bot.core.strategy_engine import MovingAverageStrategy, StrategyError, InsufficientDataError
from crypto_trading_bot.models.market_data import Signal, SignalType, Kline


# Test data generators
@st.composite
def price_data_strategy(draw, min_length=10, max_length=100, min_price=10.0, max_price=1000.0):
    """Generate realistic price data for testing."""
    length = draw(st.integers(min_value=min_length, max_value=max_length))
    
    # Start with a base price
    base_price = draw(st.floats(min_value=min_price, max_value=max_price))
    
    prices = [base_price]
    
    # Generate price movements with realistic volatility
    for _ in range(length - 1):
        # Price change between -2% and +2%
        change_percent = draw(st.floats(min_value=-0.02, max_value=0.02))
        new_price = prices[-1] * (1 + change_percent)
        
        # Ensure price stays positive and reasonable
        new_price = max(new_price, min_price)
        new_price = min(new_price, max_price)
        
        prices.append(new_price)
    
    return prices


@st.composite
def strategy_params_strategy(draw):
    """Generate valid strategy parameters."""
    short_period = draw(st.integers(min_value=5, max_value=20))
    long_period = draw(st.integers(min_value=short_period + 1, max_value=50))
    
    return short_period, long_period


@st.composite
def kline_data_strategy(draw, min_length=10, max_length=100):
    """Generate realistic kline data for testing."""
    length = draw(st.integers(min_value=min_length, max_value=max_length))
    base_time = int(datetime.now().timestamp() * 1000)
    interval_ms = 3600000  # 1 hour
    
    klines = []
    base_price = draw(st.floats(min_value=100.0, max_value=1000.0))
    
    for i in range(length):
        open_time = base_time + (i * interval_ms)
        close_time = open_time + interval_ms - 1
        
        # Generate OHLC with realistic relationships
        open_price = base_price if i == 0 else klines[-1].close_price
        
        # Price change between -1% and +1%
        change_percent = draw(st.floats(min_value=-0.01, max_value=0.01))
        close_price = open_price * (1 + change_percent)
        close_price = max(close_price, 10.0)  # Ensure positive
        
        # High and low prices
        high_price = max(open_price, close_price) * draw(st.floats(min_value=1.0, max_value=1.01))
        low_price = min(open_price, close_price) * draw(st.floats(min_value=0.99, max_value=1.0))
        
        volume = draw(st.floats(min_value=100.0, max_value=1000.0))
        
        kline = Kline(
            open_time=open_time,
            open_price=open_price,
            high_price=high_price,
            low_price=low_price,
            close_price=close_price,
            volume=volume,
            close_time=close_time,
            quote_asset_volume=volume * close_price,
            number_of_trades=draw(st.integers(min_value=10, max_value=100))
        )
        
        klines.append(kline)
        base_price = close_price
    
    return klines


class TestMovingAverageStrategyProperties:
    """Property-based tests for MovingAverageStrategy."""
    
    # Feature: crypto-trading-bot, Property 3: Moving Average Calculation Accuracy
    @given(
        prices=price_data_strategy(min_length=60, max_length=100),
        params=strategy_params_strategy()
    )
    @settings(max_examples=50, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_moving_average_calculation_accuracy_property(self, prices, params):
        """
        Property 3: Moving Average Calculation Accuracy
        
        For any valid price sequence with sufficient data points, the calculated 
        moving averages should match the mathematical definition of simple moving average.
        """
        short_period, long_period = params
        strategy = MovingAverageStrategy(short_period, long_period)
        
        # Ensure we have sufficient data
        assume(len(prices) >= long_period)
        
        # Calculate moving averages using strategy
        short_ma, long_ma = strategy.calculate_moving_averages(prices)
        
        # Calculate expected moving averages manually
        expected_short_ma = sum(prices[-short_period:]) / short_period
        expected_long_ma = sum(prices[-long_period:]) / long_period
        
        # Verify accuracy (allow small floating point differences)
        assert abs(short_ma - expected_short_ma) < 1e-10, f"Short MA mismatch: {short_ma} vs {expected_short_ma}"
        assert abs(long_ma - expected_long_ma) < 1e-10, f"Long MA mismatch: {long_ma} vs {expected_long_ma}"
        
        # Verify using pandas calculation
        price_series = pd.Series(prices)
        pandas_short_ma = price_series.rolling(window=short_period).mean().iloc[-1]
        pandas_long_ma = price_series.rolling(window=long_period).mean().iloc[-1]
        
        assert abs(short_ma - pandas_short_ma) < 1e-10, f"Short MA pandas mismatch: {short_ma} vs {pandas_short_ma}"
        assert abs(long_ma - pandas_long_ma) < 1e-10, f"Long MA pandas mismatch: {long_ma} vs {pandas_long_ma}"
    
    # Feature: crypto-trading-bot, Property 4: Signal Generation Consistency
    @given(
        klines=kline_data_strategy(min_length=60, max_length=100),
        params=strategy_params_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.large_base_example])
    def test_signal_generation_consistency_property(self, klines, params):
        """
        Property 4: Signal Generation Consistency
        
        For any price sequence, when a moving average crossover occurs, exactly one 
        signal should be generated, and no duplicate signals should be produced for 
        the same crossover event.
        """
        short_period, long_period = params
        strategy = MovingAverageStrategy(short_period, long_period)
        
        # Ensure sufficient data
        assume(len(klines) >= long_period + 2)  # Need extra for crossover detection
        
        signals = []
        
        # Process klines sequentially to simulate real-time processing
        for i in range(long_period, len(klines)):
            current_klines = klines[:i+1]
            signal = strategy.process_klines(current_klines)
            signals.append(signal)
        
        # Count actual trading signals (non-HOLD)
        buy_signals = [s for s in signals if s.signal_type == SignalType.BUY]
        sell_signals = [s for s in signals if s.signal_type == SignalType.SELL]
        
        # Verify no consecutive duplicate signals
        prev_signal_type = None
        for signal in signals:
            if signal.signal_type != SignalType.HOLD:
                assert signal.signal_type != prev_signal_type, f"Duplicate signal detected: {signal.signal_type}"
                prev_signal_type = signal.signal_type
        
        # Verify signal alternation (BUY should not directly follow BUY, etc.)
        trading_signals = [s for s in signals if s.signal_type != SignalType.HOLD]
        for i in range(1, len(trading_signals)):
            assert trading_signals[i].signal_type != trading_signals[i-1].signal_type, \
                f"Consecutive identical signals at positions {i-1} and {i}"
    
    # Feature: crypto-trading-bot, Property 5: Data Sufficiency Validation
    @given(
        prices=price_data_strategy(min_length=1, max_length=100),
        params=strategy_params_strategy()
    )
    @settings(max_examples=50, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_data_sufficiency_validation_property(self, prices, params):
        """
        Property 5: Data Sufficiency Validation
        
        For any price data sequence, signals should only be generated when the data 
        length meets or exceeds the longer moving average period requirement.
        """
        short_period, long_period = params
        strategy = MovingAverageStrategy(short_period, long_period)
        
        current_price = prices[-1] if prices else 100.0
        
        # Test data sufficiency check
        has_sufficient = strategy.has_sufficient_data(len(prices))
        expected_sufficient = len(prices) >= long_period
        
        assert has_sufficient == expected_sufficient, \
            f"Data sufficiency mismatch: got {has_sufficient}, expected {expected_sufficient} for length {len(prices)}"
        
        if len(prices) < long_period:
            # Should raise InsufficientDataError or return HOLD signal
            try:
                signal = strategy.generate_signal(prices, current_price)
                assert signal.signal_type == SignalType.HOLD, \
                    f"Expected HOLD signal for insufficient data, got {signal.signal_type}"
                assert signal.confidence == 0.0, \
                    f"Expected zero confidence for insufficient data, got {signal.confidence}"
            except InsufficientDataError:
                # This is also acceptable behavior
                pass
        else:
            # Should be able to generate signal without InsufficientDataError
            signal = strategy.generate_signal(prices, current_price)
            assert isinstance(signal, Signal), "Should return valid Signal object"
    
    @given(params=strategy_params_strategy())
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_strategy_initialization_property(self, params):
        """Test strategy initialization with valid parameters."""
        short_period, long_period = params
        
        strategy = MovingAverageStrategy(short_period, long_period)
        
        assert strategy.short_period == short_period
        assert strategy.long_period == long_period
        assert strategy._last_signal_type is None
        assert strategy._last_signal_time is None
        assert len(strategy._ma_history) == 0
    
    @given(
        short_period=st.integers(min_value=-10, max_value=0),
        long_period=st.integers(min_value=1, max_value=50)
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_invalid_parameters_property(self, short_period, long_period):
        """Test that invalid parameters raise appropriate errors."""
        with pytest.raises(ValueError):
            MovingAverageStrategy(short_period, long_period)
    
    @given(
        short_period=st.integers(min_value=10, max_value=30),
        long_period=st.integers(min_value=1, max_value=10)
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_invalid_period_relationship_property(self, short_period, long_period):
        """Test that short_period >= long_period raises error."""
        assume(short_period >= long_period)
        
        with pytest.raises(ValueError):
            MovingAverageStrategy(short_period, long_period)
    
    @given(
        prices=price_data_strategy(min_length=60, max_length=100),
        params=strategy_params_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_moving_average_positivity_property(self, prices, params):
        """Test that moving averages are always positive for positive prices."""
        short_period, long_period = params
        strategy = MovingAverageStrategy(short_period, long_period)
        
        assume(len(prices) >= long_period)
        assume(all(p > 0 for p in prices))
        
        short_ma, long_ma = strategy.calculate_moving_averages(prices)
        
        assert short_ma > 0, f"Short MA should be positive, got {short_ma}"
        assert long_ma > 0, f"Long MA should be positive, got {long_ma}"
    
    @given(
        prices=price_data_strategy(min_length=60, max_length=100),
        params=strategy_params_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_moving_average_bounds_property(self, prices, params):
        """Test that moving averages are within reasonable bounds of price data."""
        short_period, long_period = params
        strategy = MovingAverageStrategy(short_period, long_period)
        
        assume(len(prices) >= long_period)
        
        short_ma, long_ma = strategy.calculate_moving_averages(prices)
        
        # Moving averages should be within the range of recent prices
        recent_prices = prices[-long_period:]
        min_price = min(recent_prices)
        max_price = max(recent_prices)
        
        assert min_price <= short_ma <= max_price, \
            f"Short MA {short_ma} outside price range [{min_price}, {max_price}]"
        assert min_price <= long_ma <= max_price, \
            f"Long MA {long_ma} outside price range [{min_price}, {max_price}]"
    
    @given(
        klines=kline_data_strategy(min_length=60, max_length=100),
        params=strategy_params_strategy()
    )
    @settings(max_examples=20, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_signal_confidence_bounds_property(self, klines, params):
        """Test that signal confidence is always between 0 and 1."""
        short_period, long_period = params
        strategy = MovingAverageStrategy(short_period, long_period)
        
        assume(len(klines) >= long_period + 2)
        
        # Process multiple signals
        for i in range(long_period, min(len(klines), long_period + 5)):
            current_klines = klines[:i+1]
            signal = strategy.process_klines(current_klines)
            
            assert 0.0 <= signal.confidence <= 1.0, \
                f"Signal confidence {signal.confidence} outside bounds [0, 1]"
    
    @given(
        klines=kline_data_strategy(min_length=60, max_length=100),
        params=strategy_params_strategy()
    )
    @settings(max_examples=20, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_signal_metadata_completeness_property(self, klines, params):
        """Test that signals contain complete metadata."""
        short_period, long_period = params
        strategy = MovingAverageStrategy(short_period, long_period)
        
        assume(len(klines) >= long_period + 2)
        
        signal = strategy.process_klines(klines)
        
        assert signal.metadata is not None, "Signal metadata should not be None"
        
        if signal.signal_type != SignalType.HOLD or 'short_ma' in signal.metadata:
            # For trading signals or calculated HOLD signals, check metadata
            expected_keys = ['short_ma', 'long_ma', 'short_period', 'long_period']
            for key in expected_keys:
                assert key in signal.metadata, f"Missing metadata key: {key}"
    
    @given(params=strategy_params_strategy())
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_state_reset_property(self, params):
        """Test that strategy state reset works correctly."""
        short_period, long_period = params
        strategy = MovingAverageStrategy(short_period, long_period)
        
        # Simulate some state
        strategy._last_signal_type = SignalType.BUY
        strategy._last_signal_time = datetime.now()
        strategy._ma_history = [(100.0, 105.0), (101.0, 104.0)]
        
        # Reset state
        strategy.reset_state()
        
        assert strategy._last_signal_type is None
        assert strategy._last_signal_time is None
        assert len(strategy._ma_history) == 0
    
    @given(
        prices=price_data_strategy(min_length=60, max_length=100),
        params=strategy_params_strategy()
    )
    @settings(max_examples=20, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_moving_averages_series_property(self, prices, params):
        """Test that moving averages series calculation is consistent."""
        short_period, long_period = params
        strategy = MovingAverageStrategy(short_period, long_period)
        
        assume(len(prices) >= long_period)
        
        ma_series = strategy.get_moving_averages_from_prices(prices)
        
        assert len(ma_series) == len(prices), \
            f"MA series length {len(ma_series)} != prices length {len(prices)}"
        
        # Check that early periods have None values
        for i in range(long_period - 1):
            assert ma_series[i] == (None, None), \
                f"Expected None for insufficient data at index {i}, got {ma_series[i]}"
        
        # Check that later periods have valid values
        for i in range(long_period - 1, len(prices)):
            short_ma, long_ma = ma_series[i]
            if short_ma is not None and long_ma is not None:
                assert short_ma > 0, f"Short MA should be positive at index {i}"
                assert long_ma > 0, f"Long MA should be positive at index {i}"