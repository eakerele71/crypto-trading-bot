"""
Property-based tests for state persistence.

These tests verify the round-trip property of state persistence -
saving and loading state should produce equivalent results.

Feature: crypto-trading-bot, Property 14: State Persistence Round-Trip
"""

import pytest
import tempfile
import os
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
    return draw(st.floats(min_value=1.0, max_value=100000.0))


@st.composite
def quantity_strategy(draw):
    """Generate realistic order quantities."""
    return draw(st.floats(min_value=0.001, max_value=10.0))


@st.composite
def symbol_strategy(draw):
    """Generate valid trading pair symbols."""
    return draw(st.sampled_from(['BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'ADAUSDT', 'SOLUSDT']))


@st.composite
def side_strategy(draw):
    """Generate valid position sides."""
    return draw(st.sampled_from(['LONG', 'SHORT']))


@st.composite
def trade_sequence_strategy(draw):
    """Generate a sequence of trades."""
    num_trades = draw(st.integers(min_value=0, max_value=5))
    trades = []
    
    for _ in range(num_trades):
        entry_price = draw(price_strategy())
        exit_price = draw(price_strategy())
        quantity = draw(quantity_strategy())
        trades.append((entry_price, exit_price, quantity))
    
    return trades


class TestStatePersistenceProperties:
    """Property-based tests for state persistence."""
    
    # Feature: crypto-trading-bot, Property 14: State Persistence Round-Trip
    @given(
        symbol=symbol_strategy(),
        side=side_strategy(),
        entry_price=price_strategy(),
        quantity=quantity_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_state_round_trip_with_open_position_property(self, symbol, side, entry_price, quantity):
        """
        Property 14: State Persistence Round-Trip - Open position
        
        For any system state with an open position, persisting to storage and then
        recovering should restore the exact same state.
        **Validates: Requirements 7.4**
        """
        # Create temp file for persistence
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            persistence_file = f.name
        
        try:
            # Create tracker and open position
            tracker1 = PositionTracker(persistence_file=persistence_file)
            tracker1.open_position(
                symbol=symbol,
                side=side,
                entry_price=entry_price,
                quantity=quantity
            )
            
            # Get state before "crash"
            state_before = tracker1.get_state()
            position_before = tracker1.get_current_position()
            
            # Create new tracker (simulating restart)
            tracker2 = PositionTracker(persistence_file=persistence_file)
            
            # Verify state was restored
            assert tracker2.has_open_position(), "Position should be restored"
            
            position_after = tracker2.get_current_position()
            
            # Verify position details match
            assert position_after.symbol == position_before.symbol
            assert position_after.side == position_before.side
            assert abs(position_after.entry_price - position_before.entry_price) < 1e-6
            assert abs(position_after.quantity - position_before.quantity) < 1e-6
            assert position_after.status == position_before.status
            
        finally:
            if os.path.exists(persistence_file):
                os.remove(persistence_file)
    
    @given(trades=trade_sequence_strategy())
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_state_round_trip_with_trade_history_property(self, trades):
        """
        Property 14: State Persistence Round-Trip - Trade history
        
        For any trade history, persisting and recovering should preserve all trades.
        **Validates: Requirements 7.4**
        """
        # Create temp file for persistence
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            persistence_file = f.name
        
        try:
            # Create tracker and execute trades
            tracker1 = PositionTracker(persistence_file=persistence_file)
            
            for entry_price, exit_price, quantity in trades:
                tracker1.open_position('BTCUSDT', 'LONG', entry_price, quantity)
                tracker1.close_position(exit_price)
            
            # Get state before "crash"
            stats_before = tracker1.get_statistics()
            history_before = tracker1.get_trade_history()
            
            # Create new tracker (simulating restart)
            tracker2 = PositionTracker(persistence_file=persistence_file)
            
            # Verify statistics match
            stats_after = tracker2.get_statistics()
            
            assert stats_after['total_trades'] == stats_before['total_trades']
            assert stats_after['winning_trades'] == stats_before['winning_trades']
            assert stats_after['losing_trades'] == stats_before['losing_trades']
            assert abs(stats_after['total_pnl'] - stats_before['total_pnl']) < 1e-6
            
            # Verify trade history length matches
            history_after = tracker2.get_trade_history()
            assert len(history_after) == len(history_before)
            
        finally:
            if os.path.exists(persistence_file):
                os.remove(persistence_file)
    
    @given(
        entry_price=price_strategy(),
        quantity=quantity_strategy(),
        stop_loss_price=price_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_state_round_trip_preserves_stop_loss_property(self, entry_price, quantity, stop_loss_price):
        """
        Property 14: State Persistence Round-Trip - Stop loss preservation
        
        Stop loss price should be preserved through persistence.
        **Validates: Requirements 7.4**
        """
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            persistence_file = f.name
        
        try:
            # Create tracker with stop loss
            tracker1 = PositionTracker(persistence_file=persistence_file)
            tracker1.open_position(
                symbol='BTCUSDT',
                side='LONG',
                entry_price=entry_price,
                quantity=quantity,
                stop_loss_price=stop_loss_price
            )
            
            # Recover
            tracker2 = PositionTracker(persistence_file=persistence_file)
            
            position = tracker2.get_current_position()
            assert position.stop_loss_price is not None
            assert abs(position.stop_loss_price - stop_loss_price) < 1e-6
            
        finally:
            if os.path.exists(persistence_file):
                os.remove(persistence_file)
    
    @given(
        entry_price=price_strategy(),
        quantity=quantity_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_state_object_round_trip_property(self, entry_price, quantity):
        """
        Property 14: State Persistence Round-Trip - State object
        
        Getting state and restoring it should produce equivalent tracker state.
        **Validates: Requirements 7.4**
        """
        # Create tracker with some state
        tracker1 = PositionTracker()
        
        # Execute a trade
        tracker1.open_position('BTCUSDT', 'LONG', entry_price, quantity)
        tracker1.close_position(entry_price * 1.02)  # 2% profit
        
        # Open another position
        tracker1.open_position('ETHUSDT', 'LONG', entry_price / 10, quantity * 10)
        
        # Get state
        state = tracker1.get_state()
        
        # Create new tracker and restore
        tracker2 = PositionTracker()
        tracker2.restore_state(state)
        
        # Verify state matches
        assert tracker2.has_open_position() == tracker1.has_open_position()
        
        if tracker1.has_open_position():
            pos1 = tracker1.get_current_position()
            pos2 = tracker2.get_current_position()
            
            assert pos1.symbol == pos2.symbol
            assert abs(pos1.entry_price - pos2.entry_price) < 1e-6
            assert abs(pos1.quantity - pos2.quantity) < 1e-6
        
        stats1 = tracker1.get_statistics()
        stats2 = tracker2.get_statistics()
        
        assert stats1['total_trades'] == stats2['total_trades']
        assert abs(stats1['total_pnl'] - stats2['total_pnl']) < 1e-6
    
    @given(
        entry_price=price_strategy(),
        exit_price=price_strategy(),
        quantity=quantity_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_pnl_preserved_through_persistence_property(self, entry_price, exit_price, quantity):
        """
        Property 14: State Persistence Round-Trip - P&L preservation
        
        Total P&L should be exactly preserved through persistence.
        **Validates: Requirements 7.4**
        """
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            persistence_file = f.name
        
        try:
            # Create tracker and execute trade
            tracker1 = PositionTracker(persistence_file=persistence_file)
            tracker1.open_position('BTCUSDT', 'LONG', entry_price, quantity)
            record = tracker1.close_position(exit_price)
            
            expected_pnl = record.pnl
            
            # Recover
            tracker2 = PositionTracker(persistence_file=persistence_file)
            
            stats = tracker2.get_statistics()
            assert abs(stats['total_pnl'] - expected_pnl) < 1e-6
            
        finally:
            if os.path.exists(persistence_file):
                os.remove(persistence_file)
    
    @given(
        entry_price=price_strategy(),
        quantity=quantity_strategy()
    )
    @settings(max_examples=20, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_no_position_state_round_trip_property(self, entry_price, quantity):
        """
        Property 14: State Persistence Round-Trip - No position state
        
        State with no open position should be correctly persisted and recovered.
        **Validates: Requirements 7.4**
        """
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            persistence_file = f.name
        
        try:
            # Create tracker, open and close position
            tracker1 = PositionTracker(persistence_file=persistence_file)
            tracker1.open_position('BTCUSDT', 'LONG', entry_price, quantity)
            tracker1.close_position(entry_price * 1.01)
            
            assert not tracker1.has_open_position()
            
            # Recover
            tracker2 = PositionTracker(persistence_file=persistence_file)
            
            # Should not have open position
            assert not tracker2.has_open_position()
            
            # But should have trade history
            assert len(tracker2.get_trade_history()) == 1
            
        finally:
            if os.path.exists(persistence_file):
                os.remove(persistence_file)
    
    @given(
        entry_price=price_strategy(),
        quantity=quantity_strategy(),
        current_price=price_strategy()
    )
    @settings(max_examples=20, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_unrealized_pnl_preserved_property(self, entry_price, quantity, current_price):
        """
        Property 14: State Persistence Round-Trip - Unrealized P&L
        
        Unrealized P&L should be preserved through persistence.
        **Validates: Requirements 7.4**
        """
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            persistence_file = f.name
        
        try:
            # Create tracker with position and update unrealized P&L
            tracker1 = PositionTracker(persistence_file=persistence_file)
            tracker1.open_position('BTCUSDT', 'LONG', entry_price, quantity)
            tracker1.update_unrealized_pnl(current_price)
            
            expected_unrealized = (current_price - entry_price) * quantity
            
            # Force save
            tracker1._save_state()
            
            # Recover
            tracker2 = PositionTracker(persistence_file=persistence_file)
            
            position = tracker2.get_current_position()
            assert position is not None
            assert abs(position.unrealized_pnl - expected_unrealized) < 1e-6
            
        finally:
            if os.path.exists(persistence_file):
                os.remove(persistence_file)
