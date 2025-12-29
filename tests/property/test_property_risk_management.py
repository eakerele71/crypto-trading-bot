"""
Property-based tests for the risk management system.

These tests verify universal properties of the risk management implementation
using the Hypothesis library for comprehensive input coverage.
"""

import pytest
from datetime import date, timedelta
from typing import Tuple
from hypothesis import given, strategies as st, settings, assume, HealthCheck

from crypto_trading_bot.core.risk_manager import RiskManager, RiskLevel, RiskLimitExceededError
from crypto_trading_bot.models.market_data import SignalType


# Test data generators
@st.composite
def risk_manager_params_strategy(draw):
    """Generate valid risk manager parameters."""
    position_size_percent = draw(st.floats(min_value=0.1, max_value=10.0))
    stop_loss_percent = draw(st.floats(min_value=0.1, max_value=10.0))
    daily_loss_limit = draw(st.floats(min_value=1.0, max_value=20.0))
    max_position_size = draw(st.floats(min_value=0.001, max_value=1000.0))
    
    return position_size_percent, stop_loss_percent, daily_loss_limit, max_position_size


@st.composite
def account_balance_strategy(draw):
    """Generate realistic account balances."""
    return draw(st.floats(min_value=100.0, max_value=1000000.0))


@st.composite
def price_strategy(draw):
    """Generate realistic cryptocurrency prices."""
    return draw(st.floats(min_value=0.01, max_value=100000.0))


@st.composite
def signal_type_strategy(draw):
    """Generate valid signal types for trading."""
    return draw(st.sampled_from([SignalType.BUY, SignalType.SELL]))


class TestRiskManagementProperties:
    """Property-based tests for RiskManager."""
    
    # Feature: crypto-trading-bot, Property 8: Risk Management Enforcement
    @given(
        params=risk_manager_params_strategy(),
        account_balance=account_balance_strategy(),
        entry_price=price_strategy(),
        signal_type=signal_type_strategy()
    )
    @settings(max_examples=50, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_risk_management_enforcement_property(self, params, account_balance, entry_price, signal_type):
        """
        Property 8: Risk Management Enforcement
        
        For any trading scenario, the position size should never exceed the configured 
        risk percentage, and stop-losses should be set according to the specified parameters.
        """
        position_size_percent, stop_loss_percent, daily_loss_limit, max_position_size = params
        
        risk_manager = RiskManager(
            position_size_percent=position_size_percent,
            stop_loss_percent=stop_loss_percent,
            daily_loss_limit=daily_loss_limit,
            max_position_size=max_position_size
        )
        
        try:
            # Calculate position size
            position_size = risk_manager.calculate_position_size(
                account_balance, entry_price, signal_type
            )
            
            # Verify position size respects risk percentage
            risk_amount = account_balance * (position_size_percent / 100)
            expected_position_size = risk_amount / entry_price
            
            # Position size should not exceed maximum
            assert position_size <= max_position_size, \
                f"Position size {position_size} exceeds maximum {max_position_size}"
            
            # Position size should be reasonable (either calculated amount or capped at max)
            if expected_position_size <= max_position_size:
                assert abs(position_size - expected_position_size) < 1e-10, \
                    f"Position size {position_size} doesn't match expected {expected_position_size}"
            else:
                assert position_size == max_position_size, \
                    f"Position size should be capped at maximum {max_position_size}, got {position_size}"
            
            # Calculate stop loss
            stop_loss_price = risk_manager.calculate_stop_loss_price(entry_price, signal_type)
            
            # Verify stop loss is set according to parameters
            if signal_type == SignalType.BUY:
                expected_stop_loss = entry_price * (1 - stop_loss_percent / 100)
                assert abs(stop_loss_price - expected_stop_loss) < 1e-10, \
                    f"BUY stop loss {stop_loss_price} doesn't match expected {expected_stop_loss}"
                assert stop_loss_price < entry_price, \
                    f"BUY stop loss {stop_loss_price} should be below entry {entry_price}"
            else:  # SignalType.SELL
                expected_stop_loss = entry_price * (1 + stop_loss_percent / 100)
                assert abs(stop_loss_price - expected_stop_loss) < 1e-10, \
                    f"SELL stop loss {stop_loss_price} doesn't match expected {expected_stop_loss}"
                assert stop_loss_price > entry_price, \
                    f"SELL stop loss {stop_loss_price} should be above entry {entry_price}"
            
            # Verify trade size validation (only if position wasn't capped at maximum)
            expected_position_size = (account_balance * (position_size_percent / 100)) / entry_price
            if expected_position_size <= max_position_size:
                # Position wasn't capped, so validation should pass
                is_valid = risk_manager.validate_trade_size(position_size, account_balance)
                assert is_valid, f"Calculated position size {position_size} should be valid"
            
        except RiskLimitExceededError:
            # This is acceptable - risk manager correctly rejected the trade
            pass
    
    @given(
        params=risk_manager_params_strategy(),
        account_balance=account_balance_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_position_size_bounds_property(self, params, account_balance):
        """Test that position sizes are always within reasonable bounds."""
        position_size_percent, stop_loss_percent, daily_loss_limit, max_position_size = params
        
        risk_manager = RiskManager(
            position_size_percent=position_size_percent,
            stop_loss_percent=stop_loss_percent,
            daily_loss_limit=daily_loss_limit,
            max_position_size=max_position_size
        )
        
        # Test with various entry prices
        entry_prices = [1.0, 100.0, 1000.0, 50000.0]
        
        for entry_price in entry_prices:
            for signal_type in [SignalType.BUY, SignalType.SELL]:
                try:
                    position_size = risk_manager.calculate_position_size(
                        account_balance, entry_price, signal_type
                    )
                    
                    # Position size must be positive
                    assert position_size > 0, f"Position size must be positive, got {position_size}"
                    
                    # Position size must not exceed maximum
                    assert position_size <= max_position_size, \
                        f"Position size {position_size} exceeds maximum {max_position_size}"
                    
                    # Position value should not exceed reasonable percentage of balance
                    position_value = position_size * entry_price
                    max_reasonable_value = account_balance * (position_size_percent / 100) * 1.1  # 10% tolerance
                    assert position_value <= max_reasonable_value, \
                        f"Position value ${position_value:.2f} exceeds reasonable limit ${max_reasonable_value:.2f}"
                    
                except RiskLimitExceededError:
                    # Acceptable - very small position sizes may be rejected
                    pass
    
    @given(
        params=risk_manager_params_strategy(),
        entry_price=price_strategy(),
        signal_type=signal_type_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_stop_loss_consistency_property(self, params, entry_price, signal_type):
        """Test that stop-loss calculations are consistent and correct."""
        position_size_percent, stop_loss_percent, daily_loss_limit, max_position_size = params
        
        risk_manager = RiskManager(
            position_size_percent=position_size_percent,
            stop_loss_percent=stop_loss_percent,
            daily_loss_limit=daily_loss_limit,
            max_position_size=max_position_size
        )
        
        stop_loss_price = risk_manager.calculate_stop_loss_price(entry_price, signal_type)
        
        # Stop loss must be positive
        assert stop_loss_price > 0, f"Stop loss price must be positive, got {stop_loss_price}"
        
        # Calculate expected stop loss
        if signal_type == SignalType.BUY:
            expected_stop_loss = entry_price * (1 - stop_loss_percent / 100)
            assert stop_loss_price < entry_price, \
                f"BUY stop loss {stop_loss_price} should be below entry {entry_price}"
        else:  # SignalType.SELL
            expected_stop_loss = entry_price * (1 + stop_loss_percent / 100)
            assert stop_loss_price > entry_price, \
                f"SELL stop loss {stop_loss_price} should be above entry {entry_price}"
        
        # Verify calculation accuracy
        assert abs(stop_loss_price - expected_stop_loss) < 1e-10, \
            f"Stop loss {stop_loss_price} doesn't match expected {expected_stop_loss}"
        
        # Test stop loss triggering logic
        if signal_type == SignalType.BUY:
            # Price below stop loss should trigger
            trigger_price = stop_loss_price * 0.99  # 1% below stop loss
            should_trigger = risk_manager.should_place_stop_loss(entry_price, trigger_price, signal_type)
            assert should_trigger, f"Stop loss should trigger at {trigger_price} (stop: {stop_loss_price})"
            
            # Price above stop loss should not trigger
            safe_price = stop_loss_price * 1.01  # 1% above stop loss
            should_not_trigger = risk_manager.should_place_stop_loss(entry_price, safe_price, signal_type)
            assert not should_not_trigger, f"Stop loss should not trigger at {safe_price} (stop: {stop_loss_price})"
        else:  # SignalType.SELL
            # Price above stop loss should trigger
            trigger_price = stop_loss_price * 1.01  # 1% above stop loss
            should_trigger = risk_manager.should_place_stop_loss(entry_price, trigger_price, signal_type)
            assert should_trigger, f"Stop loss should trigger at {trigger_price} (stop: {stop_loss_price})"
            
            # Price below stop loss should not trigger
            safe_price = stop_loss_price * 0.99  # 1% below stop loss
            should_not_trigger = risk_manager.should_place_stop_loss(entry_price, safe_price, signal_type)
            assert not should_not_trigger, f"Stop loss should not trigger at {safe_price} (stop: {stop_loss_price})"
    
    @given(
        params=risk_manager_params_strategy(),
        account_balance=account_balance_strategy(),
        entry_price=price_strategy(),
        signal_type=signal_type_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_risk_metrics_completeness_property(self, params, account_balance, entry_price, signal_type):
        """Test that risk metrics are complete and consistent."""
        position_size_percent, stop_loss_percent, daily_loss_limit, max_position_size = params
        
        risk_manager = RiskManager(
            position_size_percent=position_size_percent,
            stop_loss_percent=stop_loss_percent,
            daily_loss_limit=daily_loss_limit,
            max_position_size=max_position_size
        )
        
        metrics = risk_manager.get_risk_metrics(account_balance, entry_price, signal_type)
        
        # Verify all metrics are present
        assert metrics.account_balance == account_balance
        assert metrics.position_size >= 0
        assert metrics.position_size_percent == position_size_percent
        assert metrics.stop_loss_percent == stop_loss_percent
        assert metrics.daily_loss_limit == daily_loss_limit
        assert isinstance(metrics.risk_level, RiskLevel)
        assert isinstance(metrics.can_trade, bool)
        
        # If position size is calculated, stop loss should be too
        if metrics.position_size > 0:
            assert metrics.stop_loss_price is not None
            assert metrics.stop_loss_price > 0
        
        # Risk level should be reasonable for new account (no losses)
        if metrics.daily_pnl >= 0:
            assert metrics.risk_level in [RiskLevel.LOW, RiskLevel.MEDIUM]
    
    @given(
        position_size_percent=st.floats(min_value=0.1, max_value=5.0),
        stop_loss_percent=st.floats(min_value=0.1, max_value=5.0),
        daily_loss_limit=st.floats(min_value=1.0, max_value=10.0),
        account_balance=account_balance_strategy()
    )
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_daily_loss_limit_enforcement_property(self, position_size_percent, stop_loss_percent, 
                                                  daily_loss_limit, account_balance):
        """Test that daily loss limits are properly enforced."""
        risk_manager = RiskManager(
            position_size_percent=position_size_percent,
            stop_loss_percent=stop_loss_percent,
            daily_loss_limit=daily_loss_limit,
            max_position_size=1000.0
        )
        
        # Initially should allow trading
        can_trade_initial = risk_manager.check_daily_loss_limit(account_balance)
        assert can_trade_initial, "Should allow trading initially"
        
        # Calculate loss limit in absolute terms
        loss_limit_amount = account_balance * (daily_loss_limit / 100)
        
        # Add losses up to but not exceeding the limit
        safe_loss = -loss_limit_amount * 0.9  # 90% of limit
        risk_manager.update_daily_pnl(safe_loss)
        
        can_trade_safe = risk_manager.check_daily_loss_limit(account_balance)
        assert can_trade_safe, "Should allow trading with losses below limit"
        
        # Add losses that exceed the limit
        excess_loss = -loss_limit_amount * 0.2  # Additional 20% of limit
        risk_manager.update_daily_pnl(excess_loss)
        
        can_trade_excess = risk_manager.check_daily_loss_limit(account_balance)
        assert not can_trade_excess, "Should halt trading when limit exceeded"
        
        # Verify halt status
        is_halted, reason = risk_manager.is_trading_halted()
        assert is_halted, "Trading should be halted"
        assert reason is not None, "Halt reason should be provided"
    
    @given(params=risk_manager_params_strategy())
    @settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    def test_risk_manager_initialization_property(self, params):
        """Test that risk manager initializes correctly with valid parameters."""
        position_size_percent, stop_loss_percent, daily_loss_limit, max_position_size = params
        
        risk_manager = RiskManager(
            position_size_percent=position_size_percent,
            stop_loss_percent=stop_loss_percent,
            daily_loss_limit=daily_loss_limit,
            max_position_size=max_position_size
        )
        
        assert risk_manager.position_size_percent == position_size_percent
        assert risk_manager.stop_loss_percent == stop_loss_percent
        assert risk_manager.daily_loss_limit == daily_loss_limit
        assert risk_manager.max_position_size == max_position_size
        
        # Should not be halted initially
        is_halted, reason = risk_manager.is_trading_halted()
        assert not is_halted, "Should not be halted initially"
        assert reason is None, "Should have no halt reason initially"
    
    @given(
        position_size_percent=st.floats(min_value=-10.0, max_value=0.0),
        stop_loss_percent=st.floats(min_value=0.1, max_value=5.0),
        daily_loss_limit=st.floats(min_value=1.0, max_value=10.0),
        max_position_size=st.floats(min_value=0.001, max_value=1000.0)
    )
    @settings(max_examples=20, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_invalid_position_size_percent_property(self, position_size_percent, stop_loss_percent, 
                                                   daily_loss_limit, max_position_size):
        """Test that invalid position size percentages are rejected."""
        with pytest.raises(ValueError):
            RiskManager(
                position_size_percent=position_size_percent,
                stop_loss_percent=stop_loss_percent,
                daily_loss_limit=daily_loss_limit,
                max_position_size=max_position_size
            )
    
    @given(
        position_size_percent=st.floats(min_value=0.1, max_value=5.0),
        stop_loss_percent=st.floats(min_value=-10.0, max_value=0.0),
        daily_loss_limit=st.floats(min_value=1.0, max_value=10.0),
        max_position_size=st.floats(min_value=0.001, max_value=1000.0)
    )
    @settings(max_examples=20, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_invalid_stop_loss_percent_property(self, position_size_percent, stop_loss_percent, 
                                               daily_loss_limit, max_position_size):
        """Test that invalid stop loss percentages are rejected."""
        with pytest.raises(ValueError):
            RiskManager(
                position_size_percent=position_size_percent,
                stop_loss_percent=stop_loss_percent,
                daily_loss_limit=daily_loss_limit,
                max_position_size=max_position_size
            )
    
    @given(
        account_balance=account_balance_strategy(),
        entry_price=price_strategy(),
        signal_type=signal_type_strategy()
    )
    @settings(max_examples=20, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
    def test_trade_validation_consistency_property(self, account_balance, entry_price, signal_type):
        """Test that trade validation is consistent with position calculations."""
        risk_manager = RiskManager(
            position_size_percent=2.0,
            stop_loss_percent=2.0,
            daily_loss_limit=5.0,
            max_position_size=100.0
        )
        
        try:
            position_size = risk_manager.calculate_position_size(
                account_balance, entry_price, signal_type
            )
            
            # If position size was calculated successfully, it should validate
            is_valid = risk_manager.validate_trade_size(position_size, account_balance)
            assert is_valid, f"Calculated position size {position_size} should be valid"
            
        except RiskLimitExceededError:
            # If position calculation failed, that's acceptable for edge cases
            pass