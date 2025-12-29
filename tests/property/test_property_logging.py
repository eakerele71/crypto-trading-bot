"""
Property-based tests for the logging system.

Property 12: Comprehensive Logging
Validates: Requirements 6.1, 6.2, 6.5
"""

import json
import tempfile
from pathlib import Path
from hypothesis import given, strategies as st, settings, HealthCheck

from crypto_trading_bot.utils.logger import (
    TradingActivityLogger, TradingActivityLog
)


# Strategies for generating test data
valid_symbols = st.sampled_from(['BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'SOLUSDT', 'XRPUSDT'])
valid_sides = st.sampled_from(['BUY', 'SELL', 'HOLD'])
valid_prices = st.floats(min_value=0.01, max_value=1000000.0, allow_nan=False, allow_infinity=False)
valid_quantities = st.floats(min_value=0.0001, max_value=1000.0, allow_nan=False, allow_infinity=False)
valid_pnl = st.floats(min_value=-100000.0, max_value=100000.0, allow_nan=False, allow_infinity=False)
valid_confidence = st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)


class TestTradingActivityLogDataclass:
    """Property tests for TradingActivityLog dataclass."""
    
    @given(
        event_type=st.sampled_from(['SIGNAL', 'ORDER', 'TRADE', 'ERROR', 'METRIC']),
        symbol=valid_symbols,
        side=valid_sides,
        price=valid_prices,
        quantity=valid_quantities
    )
    @settings(max_examples=50, suppress_health_check=[HealthCheck.too_slow])
    def test_log_entry_to_dict_excludes_none(self, event_type, symbol, side, price, quantity):
        """Property: to_dict should exclude None values."""
        log_entry = TradingActivityLog(
            timestamp="2025-01-01T00:00:00",
            event_type=event_type,
            symbol=symbol,
            side=side,
            price=price,
            quantity=quantity
        )
        
        result = log_entry.to_dict()
        
        # No None values in result
        assert all(v is not None for v in result.values())
        # Required fields present
        assert 'timestamp' in result
        assert 'event_type' in result
    
    @given(
        event_type=st.sampled_from(['SIGNAL', 'ORDER', 'TRADE', 'ERROR', 'METRIC']),
        symbol=valid_symbols,
        price=valid_prices
    )
    @settings(max_examples=50, suppress_health_check=[HealthCheck.too_slow])
    def test_log_entry_json_roundtrip(self, event_type, symbol, price):
        """Property: JSON serialization should be valid and parseable."""
        log_entry = TradingActivityLog(
            timestamp="2025-01-01T00:00:00",
            event_type=event_type,
            symbol=symbol,
            price=price
        )
        
        json_str = log_entry.to_json()
        parsed = json.loads(json_str)
        
        # Parsed values match original
        assert parsed['event_type'] == event_type
        assert parsed['symbol'] == symbol
        assert parsed['price'] == price


class TestSignalLogging:
    """Property tests for signal logging."""
    
    @given(
        buy_count=st.integers(min_value=0, max_value=20),
        sell_count=st.integers(min_value=0, max_value=20),
        hold_count=st.integers(min_value=0, max_value=20)
    )
    @settings(max_examples=30, suppress_health_check=[HealthCheck.too_slow])
    def test_signal_counts_accurate(self, buy_count, sell_count, hold_count):
        """Property: Signal counts should accurately reflect logged signals."""
        with tempfile.TemporaryDirectory() as temp_dir:
            logger = TradingActivityLogger(log_dir=temp_dir)
            
            # Log signals
            for _ in range(buy_count):
                logger.log_signal('BUY', 'BTCUSDT', 50000.0)
            for _ in range(sell_count):
                logger.log_signal('SELL', 'BTCUSDT', 50000.0)
            for _ in range(hold_count):
                logger.log_signal('HOLD', 'BTCUSDT', 50000.0)
            
            metrics = logger.get_metrics()
            
            # Verify counts
            assert metrics['total_signals'] == buy_count + sell_count + hold_count
            assert metrics['buy_signals'] == buy_count
            assert metrics['sell_signals'] == sell_count
            
            logger.close()


class TestOrderLogging:
    """Property tests for order logging."""
    
    @given(
        filled_count=st.integers(min_value=0, max_value=20),
        rejected_count=st.integers(min_value=0, max_value=20)
    )
    @settings(max_examples=30, suppress_health_check=[HealthCheck.too_slow])
    def test_order_counts_accurate(self, filled_count, rejected_count):
        """Property: Order counts should accurately reflect logged orders."""
        with tempfile.TemporaryDirectory() as temp_dir:
            logger = TradingActivityLogger(log_dir=temp_dir)
            
            # Log orders
            for i in range(filled_count):
                logger.log_order(f'ORDER_{i}', 'BTCUSDT', 'BUY', 0.1, 50000.0, 'FILLED')
            for i in range(rejected_count):
                logger.log_order(f'ORDER_R{i}', 'BTCUSDT', 'BUY', 0.1, 50000.0, 'REJECTED')
            
            metrics = logger.get_metrics()
            
            # Verify counts
            assert metrics['total_orders'] == filled_count + rejected_count
            assert metrics['successful_orders'] == filled_count
            assert metrics['failed_orders'] == rejected_count
            
            logger.close()


class TestTradeLogging:
    """Property tests for trade logging."""
    
    @given(
        winning_pnls=st.lists(st.floats(min_value=0.01, max_value=1000.0, allow_nan=False, allow_infinity=False), min_size=0, max_size=10),
        losing_pnls=st.lists(st.floats(min_value=-1000.0, max_value=-0.01, allow_nan=False, allow_infinity=False), min_size=0, max_size=10)
    )
    @settings(max_examples=30, suppress_health_check=[HealthCheck.too_slow])
    def test_pnl_tracking_accurate(self, winning_pnls, losing_pnls):
        """Property: P&L tracking should accurately sum all trades."""
        with tempfile.TemporaryDirectory() as temp_dir:
            logger = TradingActivityLogger(log_dir=temp_dir)
            
            # Log winning trades
            for pnl in winning_pnls:
                logger.log_trade('BTCUSDT', 'LONG', 50000.0, 51000.0, 0.1, pnl)
            
            # Log losing trades
            for pnl in losing_pnls:
                logger.log_trade('BTCUSDT', 'LONG', 51000.0, 50000.0, 0.1, pnl)
            
            metrics = logger.get_metrics()
            
            # Verify counts
            assert metrics['winning_trades'] == len(winning_pnls)
            assert metrics['losing_trades'] == len(losing_pnls)
            assert metrics['total_trades'] == len(winning_pnls) + len(losing_pnls)
            
            # Verify P&L sum (with floating point tolerance)
            expected_pnl = sum(winning_pnls) + sum(losing_pnls)
            assert abs(metrics['total_pnl'] - expected_pnl) < 0.01
            
            logger.close()
    
    @given(
        win_count=st.integers(min_value=0, max_value=20),
        loss_count=st.integers(min_value=0, max_value=20)
    )
    @settings(max_examples=30, suppress_health_check=[HealthCheck.too_slow])
    def test_win_rate_calculation(self, win_count, loss_count):
        """Property: Win rate should be correctly calculated."""
        with tempfile.TemporaryDirectory() as temp_dir:
            logger = TradingActivityLogger(log_dir=temp_dir)
            
            # Log trades
            for _ in range(win_count):
                logger.log_trade('BTCUSDT', 'LONG', 50000.0, 51000.0, 0.1, 100.0)
            for _ in range(loss_count):
                logger.log_trade('BTCUSDT', 'LONG', 51000.0, 50000.0, 0.1, -100.0)
            
            metrics = logger.get_metrics()
            
            total = win_count + loss_count
            if total > 0:
                expected_win_rate = (win_count / total) * 100
                assert abs(metrics['win_rate'] - expected_win_rate) < 0.01
            else:
                assert metrics['win_rate'] == 0.0
            
            logger.close()


class TestErrorLogging:
    """Property tests for error logging."""
    
    @given(error_count=st.integers(min_value=0, max_value=50))
    @settings(max_examples=30, suppress_health_check=[HealthCheck.too_slow])
    def test_error_count_accurate(self, error_count):
        """Property: Error count should accurately reflect logged errors."""
        with tempfile.TemporaryDirectory() as temp_dir:
            logger = TradingActivityLogger(log_dir=temp_dir)
            
            for i in range(error_count):
                logger.log_error('TEST_ERROR', f'Error message {i}')
            
            metrics = logger.get_metrics()
            assert metrics['errors'] == error_count
            
            logger.close()


class TestMetricsReset:
    """Property tests for metrics reset functionality."""
    
    @given(
        signal_count=st.integers(min_value=1, max_value=20),
        trade_count=st.integers(min_value=1, max_value=20),
        error_count=st.integers(min_value=1, max_value=20)
    )
    @settings(max_examples=30, suppress_health_check=[HealthCheck.too_slow])
    def test_reset_clears_all_metrics(self, signal_count, trade_count, error_count):
        """Property: Reset should clear all metrics to zero."""
        with tempfile.TemporaryDirectory() as temp_dir:
            logger = TradingActivityLogger(log_dir=temp_dir)
            
            # Add activity
            for _ in range(signal_count):
                logger.log_signal('BUY', 'BTCUSDT', 50000.0)
            for _ in range(trade_count):
                logger.log_trade('BTCUSDT', 'LONG', 50000.0, 51000.0, 0.1, 100.0)
            for _ in range(error_count):
                logger.log_error('TEST_ERROR', 'Test')
            
            # Verify non-zero
            metrics = logger.get_metrics()
            assert metrics['total_signals'] > 0
            assert metrics['total_trades'] > 0
            assert metrics['errors'] > 0
            
            # Reset
            logger.reset_metrics()
            
            # Verify all zero
            metrics = logger.get_metrics()
            assert metrics['total_signals'] == 0
            assert metrics['buy_signals'] == 0
            assert metrics['sell_signals'] == 0
            assert metrics['total_orders'] == 0
            assert metrics['successful_orders'] == 0
            assert metrics['failed_orders'] == 0
            assert metrics['total_pnl'] == 0.0
            assert metrics['winning_trades'] == 0
            assert metrics['losing_trades'] == 0
            assert metrics['errors'] == 0
            
            logger.close()


class TestLogFileIntegrity:
    """Property tests for log file integrity."""
    
    @given(
        signals=st.lists(
            st.tuples(valid_sides, valid_symbols, valid_prices),
            min_size=1, max_size=10
        )
    )
    @settings(max_examples=20, suppress_health_check=[HealthCheck.too_slow])
    def test_log_entries_are_valid_json(self, signals):
        """Property: All log entries should be valid JSON."""
        with tempfile.TemporaryDirectory() as temp_dir:
            logger = TradingActivityLogger(log_dir=temp_dir)
            
            for side, symbol, price in signals:
                logger.log_signal(side, symbol, price)
            
            # Read log file
            log_file = Path(temp_dir) / "trading_activity.log"
            
            if log_file.exists():
                with open(log_file, 'r') as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            # Each line should be valid JSON
                            parsed = json.loads(line)
                            assert 'timestamp' in parsed
                            assert 'event_type' in parsed
            
            logger.close()
