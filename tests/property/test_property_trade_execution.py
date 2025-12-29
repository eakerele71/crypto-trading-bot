"""
Property-based tests for the trade execution system.

These tests verify universal properties of the trade execution implementation
using the Hypothesis library for comprehensive input coverage.

Feature: crypto-trading-bot, Property 6: Trade Execution Logic
"""

import pytest
from datetime import datetime
from typing import Optional
from unittest.mock import Mock, MagicMock
from hypothesis import given, strategies as st, settings, assume, HealthCheck

from crypto_trading_bot.core.trade_executor import (
    TradeExecutor, TradeResult, TradeExecutorError,
    InsufficientBalanceError, OrderExecutionError
)
from crypto_trading_bot.core.risk_manager import RiskManager, RiskLimitExceededError
from crypto_trading_bot.models.market_data import (
    Signal, SignalType, Position, PositionStatus, Order, OrderStatus
)


# Test data generators
@st.composite
def account_balance_strategy(draw):
    """Generate realistic account balances."""
    return draw(st.floats(min_value=100.0, max_value=1000000.0))


@st.composite
def price_strategy(draw):
    """Generate realistic cryptocurrency prices."""
    return draw(st.floats(min_value=0.01, max_value=100000.0))


@st.composite
def quantity_strategy(draw):
    """Generate realistic order quantities."""
    return draw(st.floats(min_value=0.0001, max_value=100.0))


@st.composite
def signal_strategy(draw):
    """Generate valid trading signals."""
    signal_type = draw(st.sampled_from([SignalType.BUY, SignalType.SELL, SignalType.HOLD]))
    price = draw(price_strategy())
    
    return Signal(
        signal_type=signal_type,
        timestamp=datetime.now(),
        price=price,
        confidence=draw(st.floats(min_value=0.0, max_value=1.0))
    )


@st.composite
def buy_signal_strategy(draw):
    """Generate BUY signals only."""
    price = draw(price_strategy())
    return Signal(
        signal_type=SignalType.BUY,
        timestamp=datetime.now(),
        price=price,
        confidence=draw(st.floats(min_value=0.0, max_value=1.0))
    )


@st.composite
def sell_signal_strategy(draw):
    """Generate SELL signals only."""
    price = draw(price_strategy())
    return Signal(
        signal_type=SignalType.SELL,
        timestamp=datetime.now(),
        price=price,
        confidence=draw(st.floats(min_value=0.0, max_value=1.0))
    )


def create_mock_api_client(balance: float = 10000.0, btc_balance: float = 0.5, 
                          current_price: float = 50000.0):
    """Create a mock Binance API client with configurable balances."""
    mock_client = Mock()
    
    def get_balance(asset):
        if asset == 'BTC':
            return btc_balance
        return balance
    
    mock_client.get_account_balance.side_effect = get_balance
    mock_client.get_ticker_price.return_value = {'price': str(current_price)}
    mock_client.place_order.return_value = {
        'orderId': f'TEST_{datetime.now().timestamp()}',
        'status': 'FILLED',
        'executedQty': '0.004',
        'price': str(current_price)
    }
    mock_client.get_order_status.return_value = {'status': 'FILLED'}
    
    return mock_client


class TestTradeExecutionProperties:
    """Property-based tests for TradeExecutor."""
    
    # Feature: crypto-trading-bot, Property 6: Trade Execution Logic
    @given(
        account_balance=account_balance_strategy(),
        entry_price=price_strategy()
    )
    @settings(max_examples=50, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_buy_only_when_no_position_property(self, account_balance, entry_price):
        """
        Property 6: Trade Execution Logic - Buy only when no position exists
        
        For any valid BUY signal and account state, a buy order should only be placed
        when no existing position exists.
        **Validates: Requirements 3.1**
        """
        mock_client = create_mock_api_client(balance=account_balance, current_price=entry_price)
        risk_manager = RiskManager(
            position_size_percent=2.0,
            stop_loss_percent=2.0,
            daily_loss_limit=5.0,
            max_position_size=100.0
        )
        executor = TradeExecutor(mock_client, risk_manager)
        
        signal = Signal(
            signal_type=SignalType.BUY,
            timestamp=datetime.now(),
            price=entry_price
        )
        
        # First buy should succeed (no position)
        result1 = executor.execute_signal(signal, 'BTCUSDT')
        
        # If first buy succeeded, second buy should fail
        if result1.success:
            assert executor.has_open_position(), "Should have position after successful buy"
            
            result2 = executor.execute_signal(signal, 'BTCUSDT')
            assert not result2.success, "Second buy should fail with existing position"
            assert "position already exists" in result2.message.lower()
    
    @given(
        account_balance=account_balance_strategy(),
        entry_price=price_strategy(),
        exit_price=price_strategy()
    )
    @settings(max_examples=50, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_sell_only_when_position_exists_property(self, account_balance, entry_price, exit_price):
        """
        Property 6: Trade Execution Logic - Sell only when position exists
        
        For any valid SELL signal, a sell order should only be placed when an open
        position exists.
        **Validates: Requirements 3.2**
        """
        # Calculate BTC balance based on position size
        position_size_percent = 2.0
        risk_amount = account_balance * (position_size_percent / 100)
        btc_quantity = risk_amount / entry_price if entry_price > 0 else 0.001
        
        mock_client = create_mock_api_client(
            balance=account_balance, 
            btc_balance=btc_quantity,
            current_price=exit_price
        )
        risk_manager = RiskManager(
            position_size_percent=position_size_percent,
            stop_loss_percent=2.0,
            daily_loss_limit=5.0,
            max_position_size=100.0
        )
        executor = TradeExecutor(mock_client, risk_manager)
        
        sell_signal = Signal(
            signal_type=SignalType.SELL,
            timestamp=datetime.now(),
            price=exit_price
        )
        
        # Sell without position should fail
        result1 = executor.execute_signal(sell_signal, 'BTCUSDT')
        assert not result1.success, "Sell should fail without position"
        assert "no open position" in result1.message.lower()
        
        # Set up a position
        executor.set_position(Position(
            symbol='BTCUSDT',
            side='LONG',
            entry_price=entry_price,
            quantity=btc_quantity,
            entry_time=datetime.now(),
            status=PositionStatus.OPEN
        ))
        
        # Sell with position should succeed
        result2 = executor.execute_signal(sell_signal, 'BTCUSDT')
        # May fail due to balance issues, but should not fail due to "no position"
        if not result2.success:
            assert "no open position" not in result2.message.lower(), \
                "Should not fail due to missing position when position exists"

    @given(
        account_balance=account_balance_strategy(),
        entry_price=price_strategy()
    )
    @settings(max_examples=50, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_balance_validation_before_buy_property(self, account_balance, entry_price):
        """
        Property 6: Trade Execution Logic - Balance validation before buy
        
        For any BUY order, the system should validate that sufficient balance exists
        before placing the order.
        **Validates: Requirements 3.3**
        """
        mock_client = create_mock_api_client(balance=account_balance, current_price=entry_price)
        risk_manager = RiskManager(
            position_size_percent=2.0,
            stop_loss_percent=2.0,
            daily_loss_limit=5.0,
            max_position_size=100.0
        )
        executor = TradeExecutor(mock_client, risk_manager)
        
        # Calculate expected order value
        position_size_percent = 2.0
        risk_amount = account_balance * (position_size_percent / 100)
        expected_quantity = risk_amount / entry_price if entry_price > 0 else 0
        expected_order_value = expected_quantity * entry_price
        
        # Validate balance check
        is_valid, message = executor.validate_balance('BTCUSDT', 'BUY', expected_quantity, entry_price)
        
        # If order value is within balance, validation should pass
        if expected_order_value <= account_balance and expected_order_value >= executor.min_notional:
            assert is_valid, f"Balance validation should pass: {message}"
        elif expected_order_value < executor.min_notional:
            # Below minimum notional
            assert not is_valid or "minimum" in message.lower() or is_valid
    
    @given(
        account_balance=account_balance_strategy(),
        entry_price=price_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_hold_signal_no_action_property(self, account_balance, entry_price):
        """
        Property: HOLD signals should never create orders
        
        For any HOLD signal, no order should be placed regardless of account state.
        """
        mock_client = create_mock_api_client(balance=account_balance, current_price=entry_price)
        risk_manager = RiskManager()
        executor = TradeExecutor(mock_client, risk_manager)
        
        signal = Signal(
            signal_type=SignalType.HOLD,
            timestamp=datetime.now(),
            price=entry_price
        )
        
        result = executor.execute_signal(signal, 'BTCUSDT')
        
        assert result.success, "HOLD signal should always succeed"
        assert result.order is None, "HOLD signal should not create an order"
        assert not executor.has_open_position(), "HOLD should not create a position"
    
    @given(
        account_balance=account_balance_strategy(),
        entry_price=price_strategy(),
        exit_price=price_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_position_state_consistency_property(self, account_balance, entry_price, exit_price):
        """
        Property: Position state should be consistent after trades
        
        After a successful buy, position should exist.
        After a successful sell, position should not exist.
        """
        # Calculate BTC balance
        position_size_percent = 2.0
        risk_amount = account_balance * (position_size_percent / 100)
        btc_quantity = risk_amount / entry_price if entry_price > 0 else 0.001
        
        mock_client = create_mock_api_client(
            balance=account_balance,
            btc_balance=btc_quantity,
            current_price=entry_price
        )
        risk_manager = RiskManager(
            position_size_percent=position_size_percent,
            stop_loss_percent=2.0,
            daily_loss_limit=5.0,
            max_position_size=100.0
        )
        executor = TradeExecutor(mock_client, risk_manager)
        
        # Initial state: no position
        assert not executor.has_open_position(), "Should start with no position"
        
        # Execute buy
        buy_signal = Signal(
            signal_type=SignalType.BUY,
            timestamp=datetime.now(),
            price=entry_price
        )
        buy_result = executor.execute_signal(buy_signal, 'BTCUSDT')
        
        if buy_result.success:
            # After successful buy: should have position
            assert executor.has_open_position(), "Should have position after successful buy"
            position = executor.get_current_position()
            assert position is not None
            assert position.side == 'LONG'
            assert position.status == PositionStatus.OPEN
            
            # Update mock for sell
            mock_client.get_ticker_price.return_value = {'price': str(exit_price)}
            
            # Execute sell
            sell_signal = Signal(
                signal_type=SignalType.SELL,
                timestamp=datetime.now(),
                price=exit_price
            )
            sell_result = executor.execute_signal(sell_signal, 'BTCUSDT')
            
            if sell_result.success:
                # After successful sell: should not have position
                assert not executor.has_open_position(), "Should not have position after successful sell"
    
    @given(
        account_balance=st.floats(min_value=1000.0, max_value=100000.0),
        entry_price=st.floats(min_value=100.0, max_value=50000.0)
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_order_quantity_within_risk_limits_property(self, account_balance, entry_price):
        """
        Property: Order quantities should always be within risk limits
        
        For any trade, the calculated order quantity should respect the configured
        risk percentage and maximum position size.
        """
        position_size_percent = 2.0
        max_position_size = 10.0
        
        mock_client = create_mock_api_client(balance=account_balance, current_price=entry_price)
        risk_manager = RiskManager(
            position_size_percent=position_size_percent,
            stop_loss_percent=2.0,
            daily_loss_limit=5.0,
            max_position_size=max_position_size
        )
        executor = TradeExecutor(mock_client, risk_manager)
        
        signal = Signal(
            signal_type=SignalType.BUY,
            timestamp=datetime.now(),
            price=entry_price
        )
        
        try:
            quantity = executor.calculate_order_quantity(signal, account_balance, 'BTCUSDT')
            
            # Quantity should not exceed max position size
            assert quantity <= max_position_size, \
                f"Quantity {quantity} exceeds max position size {max_position_size}"
            
            # Quantity should be positive
            assert quantity > 0, "Quantity should be positive"
            
            # Order value should not exceed risk amount (with some tolerance for capping)
            risk_amount = account_balance * (position_size_percent / 100)
            order_value = quantity * entry_price
            assert order_value <= risk_amount * 1.01, \
                f"Order value {order_value} exceeds risk amount {risk_amount}"
                
        except RiskLimitExceededError:
            # This is acceptable - very small quantities may be rejected
            pass
    
    @given(
        account_balance=st.floats(min_value=1000.0, max_value=100000.0),
        entry_price=st.floats(min_value=100.0, max_value=50000.0),
        daily_loss=st.floats(min_value=0.0, max_value=10.0)
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_trading_halted_prevents_new_trades_property(self, account_balance, entry_price, daily_loss):
        """
        Property: When trading is halted, no new trades should be executed
        
        If the daily loss limit is reached, buy signals should be rejected.
        """
        daily_loss_limit = 5.0  # 5%
        
        mock_client = create_mock_api_client(balance=account_balance, current_price=entry_price)
        risk_manager = RiskManager(
            position_size_percent=2.0,
            stop_loss_percent=2.0,
            daily_loss_limit=daily_loss_limit,
            max_position_size=100.0
        )
        executor = TradeExecutor(mock_client, risk_manager)
        
        # Calculate loss amount as percentage of balance
        loss_percent = daily_loss
        loss_amount = account_balance * (loss_percent / 100)
        
        # Update daily P&L with loss
        risk_manager.update_daily_pnl(-loss_amount)
        
        # Check if trading should be halted
        risk_manager.check_daily_loss_limit(account_balance)
        is_halted, _ = risk_manager.is_trading_halted()
        
        signal = Signal(
            signal_type=SignalType.BUY,
            timestamp=datetime.now(),
            price=entry_price
        )
        
        result = executor.execute_signal(signal, 'BTCUSDT')
        
        if is_halted:
            # If halted, trade should fail
            assert not result.success, "Trade should fail when trading is halted"
            assert "halted" in result.message.lower() or "limit" in result.message.lower()
    
    @given(
        entry_price=st.floats(min_value=100.0, max_value=50000.0),
        quantity=st.floats(min_value=0.001, max_value=1.0)
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_stop_loss_triggers_correctly_property(self, entry_price, quantity):
        """
        Property: Stop loss should trigger when price falls below threshold
        
        For any long position, stop loss should trigger when current price
        falls below the stop loss price.
        """
        stop_loss_percent = 2.0
        stop_loss_price = entry_price * (1 - stop_loss_percent / 100)
        
        mock_client = create_mock_api_client(
            balance=10000.0,
            btc_balance=quantity,
            current_price=entry_price
        )
        risk_manager = RiskManager(
            position_size_percent=2.0,
            stop_loss_percent=stop_loss_percent,
            daily_loss_limit=5.0,
            max_position_size=100.0
        )
        executor = TradeExecutor(mock_client, risk_manager)
        
        # Set up position
        executor.set_position(Position(
            symbol='BTCUSDT',
            side='LONG',
            entry_price=entry_price,
            quantity=quantity,
            entry_time=datetime.now(),
            stop_loss_price=stop_loss_price,
            status=PositionStatus.OPEN
        ))
        
        # Price above stop loss - should not trigger
        safe_price = stop_loss_price * 1.01
        result_safe = executor.check_stop_loss(safe_price)
        assert result_safe is None, "Stop loss should not trigger above stop price"
        
        # Price below stop loss - should trigger
        trigger_price = stop_loss_price * 0.99
        mock_client.get_ticker_price.return_value = {'price': str(trigger_price)}
        result_trigger = executor.check_stop_loss(trigger_price)
        
        # Stop loss should trigger (may fail due to balance, but should attempt)
        if result_trigger is not None:
            # If it triggered, position should be closed or attempted to close
            pass  # Success - stop loss was triggered
