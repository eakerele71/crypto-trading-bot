"""
Risk management system for the crypto trading bot.

This module implements position sizing, stop-loss calculations, and daily loss limits
to protect capital and manage trading risk according to configured parameters.
"""

from typing import Dict, Any, Optional, Tuple
from datetime import datetime, date
from dataclasses import dataclass
from enum import Enum

from crypto_trading_bot.models.market_data import Signal, SignalType, Position
from crypto_trading_bot.utils.logger import get_logger


class RiskLevel(Enum):
    """Risk level indicators."""
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


@dataclass
class RiskMetrics:
    """Risk metrics and calculations."""
    account_balance: float
    position_size: float
    position_size_percent: float
    stop_loss_price: Optional[float]
    stop_loss_percent: float
    daily_pnl: float
    daily_loss_limit: float
    risk_level: RiskLevel
    can_trade: bool
    reason: Optional[str] = None


class RiskManagerError(Exception):
    """Base exception for risk manager errors."""
    pass


class RiskLimitExceededError(RiskManagerError):
    """Exception raised when risk limits are exceeded."""
    pass


class RiskManager:
    """
    Risk management system for the crypto trading bot.
    
    Handles position sizing, stop-loss calculations, daily loss limits,
    and trading halt mechanisms to protect capital.
    """
    
    def __init__(self, 
                 position_size_percent: float = 2.0,
                 stop_loss_percent: float = 2.0,
                 daily_loss_limit: float = 5.0,
                 max_position_size: float = 1000.0):
        """
        Initialize the risk manager.
        
        Args:
            position_size_percent: Percentage of account balance to risk per trade
            stop_loss_percent: Stop-loss percentage below entry price
            daily_loss_limit: Maximum daily loss percentage
            max_position_size: Maximum position size in base currency
        """
        if position_size_percent <= 0 or position_size_percent > 100:
            raise ValueError("Position size percent must be between 0 and 100")
        
        if stop_loss_percent <= 0 or stop_loss_percent > 100:
            raise ValueError("Stop loss percent must be between 0 and 100")
        
        if daily_loss_limit <= 0 or daily_loss_limit > 100:
            raise ValueError("Daily loss limit must be between 0 and 100")
        
        if max_position_size <= 0:
            raise ValueError("Max position size must be positive")
        
        self.position_size_percent = position_size_percent
        self.stop_loss_percent = stop_loss_percent
        self.daily_loss_limit = daily_loss_limit
        self.max_position_size = max_position_size
        
        self.logger = get_logger(__name__)
        
        # Daily tracking
        self._daily_pnl: Dict[date, float] = {}
        self._trading_halted = False
        self._halt_reason: Optional[str] = None
        self._last_reset_date: Optional[date] = None
        
        self.logger.info(f"RiskManager initialized: {position_size_percent}% position size, "
                        f"{stop_loss_percent}% stop loss, {daily_loss_limit}% daily limit")
    
    def calculate_position_size(self, account_balance: float, entry_price: float, 
                              signal_type: SignalType) -> float:
        """
        Calculate position size based on account balance and risk parameters.
        
        Args:
            account_balance: Current account balance
            entry_price: Entry price for the position
            signal_type: Type of trading signal
            
        Returns:
            Position size in base currency units
            
        Raises:
            RiskManagerError: If calculation fails
            RiskLimitExceededError: If risk limits are exceeded
        """
        if account_balance <= 0:
            raise RiskManagerError("Account balance must be positive")
        
        if entry_price <= 0:
            raise RiskManagerError("Entry price must be positive")
        
        if signal_type not in [SignalType.BUY, SignalType.SELL]:
            raise RiskManagerError(f"Invalid signal type for position sizing: {signal_type}")
        
        try:
            # Calculate risk amount (percentage of account balance)
            risk_amount = account_balance * (self.position_size_percent / 100)
            
            # Calculate position size based on entry price
            position_size = risk_amount / entry_price
            
            # Apply maximum position size limit
            if position_size > self.max_position_size:
                self.logger.warning(f"Position size {position_size:.6f} exceeds maximum {self.max_position_size}")
                position_size = self.max_position_size
            
            # Ensure minimum viable position size
            min_position_size = 0.000001  # Minimum for most crypto pairs
            if position_size < min_position_size:
                raise RiskLimitExceededError(f"Calculated position size {position_size:.8f} below minimum {min_position_size}")
            
            self.logger.debug(f"Calculated position size: {position_size:.6f} "
                            f"(risk: ${risk_amount:.2f}, entry: ${entry_price:.2f})")
            
            return position_size
            
        except Exception as e:
            if isinstance(e, (RiskManagerError, RiskLimitExceededError)):
                raise
            raise RiskManagerError(f"Position size calculation failed: {e}")
    
    def calculate_stop_loss_price(self, entry_price: float, signal_type: SignalType) -> float:
        """
        Calculate stop-loss price based on entry price and risk parameters.
        
        Args:
            entry_price: Entry price for the position
            signal_type: Type of trading signal (BUY or SELL)
            
        Returns:
            Stop-loss price
            
        Raises:
            RiskManagerError: If calculation fails
        """
        if entry_price <= 0:
            raise RiskManagerError("Entry price must be positive")
        
        if signal_type not in [SignalType.BUY, SignalType.SELL]:
            raise RiskManagerError(f"Invalid signal type for stop loss: {signal_type}")
        
        try:
            if signal_type == SignalType.BUY:
                # For long positions, stop loss is below entry price
                stop_loss_price = entry_price * (1 - self.stop_loss_percent / 100)
            else:  # SignalType.SELL
                # For short positions, stop loss is above entry price
                stop_loss_price = entry_price * (1 + self.stop_loss_percent / 100)
            
            if stop_loss_price <= 0:
                raise RiskManagerError("Calculated stop loss price is not positive")
            
            self.logger.debug(f"Calculated stop loss: ${stop_loss_price:.2f} "
                            f"({self.stop_loss_percent}% from entry ${entry_price:.2f})")
            
            return stop_loss_price
            
        except Exception as e:
            if isinstance(e, RiskManagerError):
                raise
            raise RiskManagerError(f"Stop loss calculation failed: {e}")
    
    def validate_trade_size(self, position_size: float, account_balance: float) -> bool:
        """
        Validate if trade size is within acceptable risk limits.
        
        Args:
            position_size: Proposed position size
            account_balance: Current account balance
            
        Returns:
            True if trade size is acceptable
        """
        if position_size <= 0 or account_balance <= 0:
            return False
        
        # Check maximum position size
        if position_size > self.max_position_size:
            self.logger.warning(f"Position size {position_size:.6f} exceeds maximum {self.max_position_size}")
            return False
        
        # If position size is at or below maximum, it's valid
        # The position was either calculated correctly or capped by calculate_position_size
        return True
    
    def should_place_stop_loss(self, entry_price: float, current_price: float, 
                              signal_type: SignalType) -> bool:
        """
        Determine if stop-loss should be triggered based on current price.
        
        Args:
            entry_price: Original entry price
            current_price: Current market price
            signal_type: Type of position (BUY or SELL)
            
        Returns:
            True if stop-loss should be triggered
        """
        if entry_price <= 0 or current_price <= 0:
            return False
        
        try:
            stop_loss_price = self.calculate_stop_loss_price(entry_price, signal_type)
            
            if signal_type == SignalType.BUY:
                # Long position: trigger if current price falls below stop loss
                should_trigger = current_price <= stop_loss_price
            else:  # SignalType.SELL
                # Short position: trigger if current price rises above stop loss
                should_trigger = current_price >= stop_loss_price
            
            if should_trigger:
                self.logger.warning(f"Stop loss triggered: current ${current_price:.2f}, "
                                  f"stop loss ${stop_loss_price:.2f}, entry ${entry_price:.2f}")
            
            return should_trigger
            
        except RiskManagerError:
            # If we can't calculate stop loss, err on the side of caution
            return False
    
    def update_daily_pnl(self, pnl_change: float, trade_date: Optional[date] = None) -> None:
        """
        Update daily P&L tracking.
        
        Args:
            pnl_change: Change in P&L (positive for profit, negative for loss)
            trade_date: Date of the trade (uses today if None)
        """
        if trade_date is None:
            trade_date = date.today()
        
        # Reset daily tracking if it's a new day
        self._reset_daily_tracking_if_needed(trade_date)
        
        # Update daily P&L
        if trade_date not in self._daily_pnl:
            self._daily_pnl[trade_date] = 0.0
        
        self._daily_pnl[trade_date] += pnl_change
        
        self.logger.debug(f"Updated daily P&L for {trade_date}: ${self._daily_pnl[trade_date]:.2f}")
    
    def check_daily_loss_limit(self, account_balance: float, trade_date: Optional[date] = None) -> bool:
        """
        Check if daily loss limit has been reached.
        
        Args:
            account_balance: Current account balance
            trade_date: Date to check (uses today if None)
            
        Returns:
            True if trading should continue, False if daily limit reached
        """
        if trade_date is None:
            trade_date = date.today()
        
        # Reset daily tracking if it's a new day
        self._reset_daily_tracking_if_needed(trade_date)
        
        # Get daily P&L
        daily_pnl = self._daily_pnl.get(trade_date, 0.0)
        
        # Calculate loss limit in absolute terms
        loss_limit_amount = account_balance * (self.daily_loss_limit / 100)
        
        # Check if loss limit exceeded (daily_pnl is negative for losses)
        if daily_pnl <= -loss_limit_amount:
            if not self._trading_halted:
                self._trading_halted = True
                self._halt_reason = f"Daily loss limit reached: ${daily_pnl:.2f} (limit: ${-loss_limit_amount:.2f})"
                self.logger.warning(f"Trading halted: {self._halt_reason}")
            return False
        
        return True
    
    def is_trading_halted(self) -> Tuple[bool, Optional[str]]:
        """
        Check if trading is currently halted.
        
        Returns:
            Tuple of (is_halted, reason)
        """
        # Reset halt status if it's a new day
        today = date.today()
        if self._trading_halted and self._last_reset_date != today:
            self._reset_daily_tracking_if_needed(today)
        
        return self._trading_halted, self._halt_reason
    
    def _reset_daily_tracking_if_needed(self, current_date: date) -> None:
        """Reset daily tracking if it's a new day."""
        if self._last_reset_date != current_date:
            self._last_reset_date = current_date
            
            # Reset trading halt status for new day
            if self._trading_halted:
                self._trading_halted = False
                self._halt_reason = None
                self.logger.info(f"Daily reset: Trading halt lifted for {current_date}")
            
            # Keep only recent daily P&L data (last 30 days)
            cutoff_date = current_date
            dates_to_remove = [d for d in self._daily_pnl.keys() 
                             if (cutoff_date - d).days > 30]
            for old_date in dates_to_remove:
                del self._daily_pnl[old_date]
    
    def get_risk_metrics(self, account_balance: float, current_price: float, 
                        signal_type: SignalType) -> RiskMetrics:
        """
        Get comprehensive risk metrics for a potential trade.
        
        Args:
            account_balance: Current account balance
            current_price: Current market price
            signal_type: Type of trading signal
            
        Returns:
            RiskMetrics object with all risk calculations
        """
        try:
            # Calculate position size
            position_size = self.calculate_position_size(account_balance, current_price, signal_type)
            
            # Calculate stop loss
            stop_loss_price = self.calculate_stop_loss_price(current_price, signal_type)
            
            # Get daily P&L
            today = date.today()
            daily_pnl = self._daily_pnl.get(today, 0.0)
            
            # Check if trading is allowed
            can_trade = self.check_daily_loss_limit(account_balance, today)
            is_halted, halt_reason = self.is_trading_halted()
            
            if is_halted:
                can_trade = False
            
            # Determine risk level
            risk_level = self._calculate_risk_level(account_balance, daily_pnl)
            
            return RiskMetrics(
                account_balance=account_balance,
                position_size=position_size,
                position_size_percent=self.position_size_percent,
                stop_loss_price=stop_loss_price,
                stop_loss_percent=self.stop_loss_percent,
                daily_pnl=daily_pnl,
                daily_loss_limit=self.daily_loss_limit,
                risk_level=risk_level,
                can_trade=can_trade,
                reason=halt_reason if is_halted else None
            )
            
        except Exception as e:
            # Return safe defaults if calculation fails
            return RiskMetrics(
                account_balance=account_balance,
                position_size=0.0,
                position_size_percent=self.position_size_percent,
                stop_loss_price=None,
                stop_loss_percent=self.stop_loss_percent,
                daily_pnl=self._daily_pnl.get(date.today(), 0.0),
                daily_loss_limit=self.daily_loss_limit,
                risk_level=RiskLevel.CRITICAL,
                can_trade=False,
                reason=f"Risk calculation error: {e}"
            )
    
    def _calculate_risk_level(self, account_balance: float, daily_pnl: float) -> RiskLevel:
        """Calculate current risk level based on daily P&L."""
        if account_balance <= 0:
            return RiskLevel.CRITICAL
        
        # Calculate daily loss percentage
        daily_loss_percent = abs(daily_pnl) / account_balance * 100 if daily_pnl < 0 else 0
        
        # Determine risk level
        if daily_loss_percent >= self.daily_loss_limit * 0.8:  # 80% of limit
            return RiskLevel.CRITICAL
        elif daily_loss_percent >= self.daily_loss_limit * 0.6:  # 60% of limit
            return RiskLevel.HIGH
        elif daily_loss_percent >= self.daily_loss_limit * 0.3:  # 30% of limit
            return RiskLevel.MEDIUM
        else:
            return RiskLevel.LOW
    
    def get_daily_statistics(self) -> Dict[str, Any]:
        """
        Get daily risk management statistics.
        
        Returns:
            Dictionary with daily statistics
        """
        today = date.today()
        daily_pnl = self._daily_pnl.get(today, 0.0)
        is_halted, halt_reason = self.is_trading_halted()
        
        return {
            'date': today.isoformat(),
            'daily_pnl': daily_pnl,
            'daily_loss_limit_percent': self.daily_loss_limit,
            'position_size_percent': self.position_size_percent,
            'stop_loss_percent': self.stop_loss_percent,
            'max_position_size': self.max_position_size,
            'trading_halted': is_halted,
            'halt_reason': halt_reason,
            'total_trading_days': len(self._daily_pnl)
        }
    
    def reset_daily_limits(self, force: bool = False) -> None:
        """
        Reset daily limits (for testing or manual override).
        
        Args:
            force: Force reset even if not a new day
        """
        if force:
            self._trading_halted = False
            self._halt_reason = None
            self._last_reset_date = date.today()
            # Also reset today's P&L when forcing reset
            today = date.today()
            if today in self._daily_pnl:
                self._daily_pnl[today] = 0.0
            self.logger.info("Daily limits forcefully reset")
        else:
            self._reset_daily_tracking_if_needed(date.today())