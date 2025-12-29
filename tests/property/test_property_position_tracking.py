"""
Property-based tests for the position tracking system.

These tests verify universal properties of the position tracking implementation
using the Hypothesis library for comprehensive input coverage.

Feature: crypto-trading-bot, Property 7: Position Tracking Consistency
"""

import pytest
from datetime import datetime
from typing import List
from hypothesis import given, strategies as st, settings, assume, HealthCheck

from crypto_trading_bot.core.position_tracker import (
    PositionTracker, TradeRecord, PositionState, PositionTrackerError
)
from crypto_trading_bot.models.market_data import Position, PositionStatus


# Test data generators
@st.composite
def price_strategy(draw):
    """Generate realistic cryptocurrency prices."""
    return draw(st.floats(min_value=0.01, max_value=100000.0))


@st.composite
def quantity_strategy(draw):
    """Generate realistic order quantities."""
    return draw(st.floats(min_value=0.0001, max_value=100.0))


@st.composite
def symbol_strategy(draw):
    """Generate valid trading pair symbols."""
    return draw(st.sampled_from(['BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'ADAUSDT', 'SOLUSDT']))


@st.composite
def side_strategy(draw):
    """Generate valid position sides."""
    return draw(st.sampled_from(['LONG', 'SHORT']))


class TestPositionTrackingProperties:
    """Property-based tests for PositionTracker."""
    
    # Feature: crypto-trading-bot, Property 7: Position Tracking Consistency
    @given(
        symbol=symbol_strategy(),
        side=side_strategy(),
        entry_price=price_strategy(),
        quantity=quantity_strategy()
    )
    @settings(max_examples=50, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_position_state_after_open_property(self, symbol, side, entry_price, quantity):
        """
        Property 7: Position Tracking Consistency - State after open
        
        For any valid position parameters, after opening a position, the tracker
        should correctly reflect the position state.
        **Validates: Requirements 3.4**
        """
        tracker = PositionTracker()
        
        # Open position
        position = tracker.open_position(
            symbol=symbol,
            side=side,
            entry_price=entry_price,
            quantity=quantity
        )
        
        # Verify position state
        assert tracker.has_open_position(), "Should have open position"
        
        current = tracker.get_current_position()
        assert current is not None
        assert current.symbol == symbol
        assert current.side == side
        assert current.entry_price == entry_price
        assert current.quantity == quantity
        assert current.status == PositionStatus.OPEN
        
        # Trade history should have one entry
        history = tracker.get_trade_history()
        assert len(history) == 1
        assert history[0].symbol == symbol
        assert history[0].status == 'OPEN'
    
    @given(
        entry_price=price_strategy(),
        exit_price=price_strategy(),
        quantity=quantity_strategy()
    )
    @settings(max_examples=50, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_pnl_calculation_long_property(self, entry_price, exit_price, quantity):
        """
        Property 7: Position Tracking Consistency - P&L calculation for LONG
        
        For any LONG position, P&L should be calculated as (exit - entry) * quantity.
        **Validates: Requirements 3.4**
        """
        tracker = PositionTracker()
        
        # Open LONG position
        tracker.open_position(
            symbol='BTCUSDT',
            side='LONG',
            entry_price=entry_price,
            quantity=quantity
        )
        
        # Close position
        trade_record = tracker.close_position(exit_price=exit_price)
        
        # Verify P&L calculation
        expected_pnl = (exit_price - entry_price) * quantity
        assert abs(trade_record.pnl - expected_pnl) < 1e-6, \
            f"P&L {trade_record.pnl} doesn't match expected {expected_pnl}"
        
        # Verify P&L percentage
        expected_pnl_percent = (expected_pnl / (entry_price * quantity)) * 100
        assert abs(trade_record.pnl_percent - expected_pnl_percent) < 1e-6
    
    @given(
        entry_price=price_strategy(),
        exit_price=price_strategy(),
        quantity=quantity_strategy()
    )
    @settings(max_examples=50, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_pnl_calculation_short_property(self, entry_price, exit_price, quantity):
        """
        Property 7: Position Tracking Consistency - P&L calculation for SHORT
        
        For any SHORT position, P&L should be calculated as (entry - exit) * quantity.
        **Validates: Requirements 3.4**
        """
        tracker = PositionTracker()
        
        # Open SHORT position
        tracker.open_position(
            symbol='BTCUSDT',
            side='SHORT',
            entry_price=entry_price,
            quantity=quantity
        )
        
        # Close position
        trade_record = tracker.close_position(exit_price=exit_price)
        
        # Verify P&L calculation
        expected_pnl = (entry_price - exit_price) * quantity
        assert abs(trade_record.pnl - expected_pnl) < 1e-6, \
            f"P&L {trade_record.pnl} doesn't match expected {expected_pnl}"

    @given(
        entry_price=price_strategy(),
        current_price=price_strategy(),
        quantity=quantity_strategy()
    )
    @settings(max_examples=50, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_unrealized_pnl_consistency_property(self, entry_price, current_price, quantity):
        """
        Property 7: Position Tracking Consistency - Unrealized P&L
        
        For any open position, unrealized P&L should be correctly calculated
        based on current price.
        **Validates: Requirements 3.4**
        """
        tracker = PositionTracker()
        
        # Open LONG position
        tracker.open_position(
            symbol='BTCUSDT',
            side='LONG',
            entry_price=entry_price,
            quantity=quantity
        )
        
        # Update unrealized P&L
        unrealized_pnl = tracker.update_unrealized_pnl(current_price)
        
        # Verify calculation
        expected_pnl = (current_price - entry_price) * quantity
        assert abs(unrealized_pnl - expected_pnl) < 1e-6
        
        # Verify position reflects updated P&L
        position = tracker.get_current_position()
        assert abs(position.unrealized_pnl - expected_pnl) < 1e-6
    
    @given(
        entry_price=price_strategy(),
        exit_price=price_strategy(),
        quantity=quantity_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_position_cleared_after_close_property(self, entry_price, exit_price, quantity):
        """
        Property: Position should be cleared after closing
        
        After closing a position, has_open_position should return False.
        """
        tracker = PositionTracker()
        
        # Open and close position
        tracker.open_position('BTCUSDT', 'LONG', entry_price, quantity)
        tracker.close_position(exit_price)
        
        # Verify position is cleared
        assert not tracker.has_open_position()
        assert tracker.get_current_position() is None
    
    @given(
        num_trades=st.integers(min_value=1, max_value=10),
        entry_price=price_strategy(),
        quantity=quantity_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_statistics_consistency_property(self, num_trades, entry_price, quantity):
        """
        Property: Statistics should be consistent with trade history
        
        Total trades, winning trades, and losing trades should match the trade history.
        """
        tracker = PositionTracker()
        
        winning = 0
        losing = 0
        total_pnl = 0.0
        
        for i in range(num_trades):
            # Alternate between winning and losing trades
            exit_price = entry_price * (1.02 if i % 2 == 0 else 0.98)
            
            tracker.open_position('BTCUSDT', 'LONG', entry_price, quantity)
            record = tracker.close_position(exit_price)
            
            if record.pnl > 0:
                winning += 1
            else:
                losing += 1
            total_pnl += record.pnl
        
        stats = tracker.get_statistics()
        
        assert stats['total_trades'] == num_trades
        assert stats['winning_trades'] == winning
        assert stats['losing_trades'] == losing
        assert abs(stats['total_pnl'] - total_pnl) < 1e-6
    
    @given(
        entry_price=price_strategy(),
        quantity=quantity_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_cannot_open_duplicate_position_property(self, entry_price, quantity):
        """
        Property: Cannot open a second position when one exists
        
        Opening a position when one already exists should raise an error.
        """
        tracker = PositionTracker()
        
        # Open first position
        tracker.open_position('BTCUSDT', 'LONG', entry_price, quantity)
        
        # Try to open second position
        with pytest.raises(PositionTrackerError):
            tracker.open_position('ETHUSDT', 'LONG', entry_price, quantity)
    
    @given(exit_price=price_strategy())
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_cannot_close_without_position_property(self, exit_price):
        """
        Property: Cannot close when no position exists
        
        Closing a position when none exists should raise an error.
        """
        tracker = PositionTracker()
        
        with pytest.raises(PositionTrackerError):
            tracker.close_position(exit_price)
    
    @given(
        entry_price=price_strategy(),
        exit_price=price_strategy(),
        quantity=quantity_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_trade_history_grows_correctly_property(self, entry_price, exit_price, quantity):
        """
        Property: Trade history should grow with each trade
        
        Each open position should add one entry to trade history.
        """
        tracker = PositionTracker()
        
        # Execute 3 trades
        for i in range(3):
            initial_count = len(tracker.get_trade_history())
            
            tracker.open_position('BTCUSDT', 'LONG', entry_price, quantity)
            
            # History should grow by 1 after open
            assert len(tracker.get_trade_history()) == initial_count + 1
            
            tracker.close_position(exit_price)
            
            # History count should remain the same after close (just updates status)
            assert len(tracker.get_trade_history()) == initial_count + 1
        
        # Final count should be 3
        assert len(tracker.get_trade_history()) == 3
    
    @given(
        entry_price=price_strategy(),
        quantity=quantity_strategy(),
        stop_loss_price=price_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_stop_loss_price_preserved_property(self, entry_price, quantity, stop_loss_price):
        """
        Property: Stop loss price should be preserved in position
        
        The stop loss price set during open should be preserved.
        """
        tracker = PositionTracker()
        
        tracker.open_position(
            symbol='BTCUSDT',
            side='LONG',
            entry_price=entry_price,
            quantity=quantity,
            stop_loss_price=stop_loss_price
        )
        
        position = tracker.get_current_position()
        assert position.stop_loss_price == stop_loss_price
