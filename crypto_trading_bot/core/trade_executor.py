"""
Trade execution system for the crypto trading bot.

This module implements order placement, balance validation, and order confirmation
for executing trades based on generated signals.
"""

from typing import Dict, Any, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass
from enum import Enum

from crypto_trading_bot.core.binance_client import BinanceClient, BinanceClientError
from crypto_trading_bot.core.risk_manager import RiskManager, RiskLimitExceededError
from crypto_trading_bot.models.market_data import Signal, SignalType, Order, OrderStatus, Position, PositionStatus
from crypto_trading_bot.utils.logger import get_logger


class TradeExecutorError(Exception):
    """Base exception for trade executor errors."""
    pass


class InsufficientBalanceError(TradeExecutorError):
    """Exception raised when account balance is insufficient."""
    pass


class OrderExecutionError(TradeExecutorError):
    """Exception raised when order execution fails."""
    pass


class PositionError(TradeExecutorError):
    """Exception raised for position-related errors."""
    pass


@dataclass
class TradeResult:
    """Result of a trade execution attempt."""
    success: bool
    order: Optional[Order]
    message: str
    executed_quantity: float = 0.0
    executed_price: float = 0.0
    commission: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            'success': self.success,
            'order': self.order.order_id if self.order else None,
            'message': self.message,
            'executed_quantity': self.executed_quantity,
            'executed_price': self.executed_price,
            'commission': self.commission
        }


class TradeExecutor:
    """
    Trade execution system for the crypto trading bot.
    
    Handles order placement, balance validation, and order confirmation
    for executing trades based on generated signals.
    """
    
    def __init__(self, api_client: BinanceClient, risk_manager: RiskManager,
                 min_notional: float = 10.0):
        """
        Initialize the trade executor.
        
        Args:
            api_client: Binance API client instance
            risk_manager: Risk manager instance
            min_notional: Minimum order value in quote currency (default: $10)
        """
        self.api_client = api_client
        self.risk_manager = risk_manager
        self.min_notional = min_notional
        self.logger = get_logger(__name__)
        
        # Current position tracking
        self._current_position: Optional[Position] = None
        
        # Order history
        self._order_history: list = []
        
        self.logger.info("TradeExecutor initialized")
    
    def get_account_balance(self, asset: str) -> float:
        """
        Get account balance for a specific asset.
        
        Args:
            asset: Asset symbol (e.g., 'USDT', 'BTC')
            
        Returns:
            Available balance as float
            
        Raises:
            TradeExecutorError: If balance retrieval fails
        """
        try:
            balance = self.api_client.get_account_balance(asset)
            self.logger.debug(f"Account balance for {asset}: {balance}")
            return balance
        except BinanceClientError as e:
            raise TradeExecutorError(f"Failed to get account balance: {e}")
    
    def validate_balance(self, symbol: str, side: str, quantity: float, 
                        price: float) -> Tuple[bool, str]:
        """
        Validate if account has sufficient balance for the trade.
        
        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            side: Order side ('BUY' or 'SELL')
            quantity: Order quantity
            price: Current price
            
        Returns:
            Tuple of (is_valid, message)
        """
        try:
            if side == 'BUY':
                # For buy orders, need quote currency (e.g., USDT)
                quote_asset = self._get_quote_asset(symbol)
                required_balance = quantity * price
                available_balance = self.get_account_balance(quote_asset)
                
                if available_balance < required_balance:
                    return False, f"Insufficient {quote_asset} balance: {available_balance:.2f} < {required_balance:.2f}"
                
            else:  # SELL
                # For sell orders, need base currency (e.g., BTC)
                base_asset = self._get_base_asset(symbol)
                available_balance = self.get_account_balance(base_asset)
                
                if available_balance < quantity:
                    return False, f"Insufficient {base_asset} balance: {available_balance:.8f} < {quantity:.8f}"
            
            # Check minimum notional value
            notional_value = quantity * price
            if notional_value < self.min_notional:
                return False, f"Order value {notional_value:.2f} below minimum {self.min_notional}"
            
            return True, "Balance validation passed"
            
        except Exception as e:
            return False, f"Balance validation error: {e}"
    
    def calculate_order_quantity(self, signal: Signal, account_balance: float,
                                symbol: str) -> float:
        """
        Calculate order quantity based on signal and risk parameters.
        
        Args:
            signal: Trading signal
            account_balance: Current account balance in quote currency
            symbol: Trading pair symbol
            
        Returns:
            Order quantity in base currency
            
        Raises:
            RiskLimitExceededError: If risk limits prevent the trade
        """
        try:
            # Use risk manager to calculate position size
            position_size = self.risk_manager.calculate_position_size(
                account_balance=account_balance,
                entry_price=signal.price,
                signal_type=signal.signal_type
            )
            
            self.logger.debug(f"Calculated order quantity: {position_size:.8f}")
            return position_size
            
        except RiskLimitExceededError:
            raise
        except Exception as e:
            raise TradeExecutorError(f"Failed to calculate order quantity: {e}")

    def place_market_order(self, symbol: str, side: str, quantity: float) -> Order:
        """
        Place a market order.
        
        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            side: Order side ('BUY' or 'SELL')
            quantity: Order quantity
            
        Returns:
            Order object with execution details
            
        Raises:
            OrderExecutionError: If order placement fails
            InsufficientBalanceError: If balance is insufficient
        """
        try:
            # Get current price for validation
            ticker = self.api_client.get_ticker_price(symbol)
            current_price = float(ticker['price'])
            
            # Validate balance
            is_valid, message = self.validate_balance(symbol, side, quantity, current_price)
            if not is_valid:
                raise InsufficientBalanceError(message)
            
            # Validate trade size with risk manager
            account_balance = self.get_account_balance(self._get_quote_asset(symbol))
            if not self.risk_manager.validate_trade_size(quantity, account_balance):
                raise RiskLimitExceededError("Trade size exceeds risk limits")
            
            self.logger.info(f"Placing {side} market order: {quantity:.8f} {symbol} @ ~${current_price:.2f}")
            
            # Place the order
            order_response = self.api_client.place_order(
                symbol=symbol,
                side=side,
                order_type='MARKET',
                quantity=quantity
            )
            
            # Create Order object from response
            order = self._create_order_from_response(order_response, symbol, side, quantity)
            
            # Add to order history
            self._order_history.append(order)
            
            self.logger.info(f"Order placed successfully: {order.order_id}")
            return order
            
        except (InsufficientBalanceError, RiskLimitExceededError):
            raise
        except BinanceClientError as e:
            raise OrderExecutionError(f"Order placement failed: {e}")
        except Exception as e:
            raise OrderExecutionError(f"Unexpected error placing order: {e}")
    
    def execute_signal(self, signal: Signal, symbol: str) -> TradeResult:
        """
        Execute a trading signal.
        
        Args:
            signal: Trading signal to execute
            symbol: Trading pair symbol
            
        Returns:
            TradeResult with execution details
        """
        try:
            # Check if trading is halted
            is_halted, halt_reason = self.risk_manager.is_trading_halted()
            if is_halted:
                return TradeResult(
                    success=False,
                    order=None,
                    message=f"Trading halted: {halt_reason}"
                )
            
            # Handle different signal types
            if signal.signal_type == SignalType.HOLD:
                return TradeResult(
                    success=True,
                    order=None,
                    message="HOLD signal - no action taken"
                )
            
            elif signal.signal_type == SignalType.BUY:
                return self._execute_buy_signal(signal, symbol)
            
            elif signal.signal_type == SignalType.SELL:
                return self._execute_sell_signal(signal, symbol)
            
            else:
                return TradeResult(
                    success=False,
                    order=None,
                    message=f"Unknown signal type: {signal.signal_type}"
                )
                
        except Exception as e:
            self.logger.error(f"Signal execution failed: {e}")
            return TradeResult(
                success=False,
                order=None,
                message=f"Execution error: {e}"
            )
    
    def _execute_buy_signal(self, signal: Signal, symbol: str) -> TradeResult:
        """Execute a buy signal."""
        # Check if we already have a position
        if self._current_position is not None and self._current_position.status == PositionStatus.OPEN:
            return TradeResult(
                success=False,
                order=None,
                message="Cannot buy: position already exists"
            )
        
        try:
            # Get account balance
            quote_asset = self._get_quote_asset(symbol)
            account_balance = self.get_account_balance(quote_asset)
            
            # Check daily loss limit
            if not self.risk_manager.check_daily_loss_limit(account_balance):
                return TradeResult(
                    success=False,
                    order=None,
                    message="Daily loss limit reached - trading halted"
                )
            
            # Calculate order quantity
            quantity = self.calculate_order_quantity(signal, account_balance, symbol)
            
            # Place the order
            order = self.place_market_order(symbol, 'BUY', quantity)
            
            # Create position
            stop_loss_price = self.risk_manager.calculate_stop_loss_price(
                signal.price, SignalType.BUY
            )
            
            self._current_position = Position(
                symbol=symbol,
                side='LONG',
                entry_price=signal.price,
                quantity=quantity,
                entry_time=datetime.now(),
                stop_loss_price=stop_loss_price,
                status=PositionStatus.OPEN
            )
            
            self.logger.info(f"BUY executed: {quantity:.8f} {symbol} @ ${signal.price:.2f}, "
                           f"stop loss @ ${stop_loss_price:.2f}")
            
            return TradeResult(
                success=True,
                order=order,
                message="BUY order executed successfully",
                executed_quantity=quantity,
                executed_price=signal.price
            )
            
        except InsufficientBalanceError as e:
            self.logger.warning(f"Insufficient balance for buy: {e}")
            return TradeResult(
                success=False,
                order=None,
                message=str(e)
            )
        except RiskLimitExceededError as e:
            self.logger.warning(f"Risk limit exceeded: {e}")
            return TradeResult(
                success=False,
                order=None,
                message=str(e)
            )
        except Exception as e:
            self.logger.error(f"Buy execution failed: {e}")
            return TradeResult(
                success=False,
                order=None,
                message=f"Buy execution error: {e}"
            )
    
    def _execute_sell_signal(self, signal: Signal, symbol: str) -> TradeResult:
        """Execute a sell signal."""
        # Check if we have a position to close
        if self._current_position is None or self._current_position.status != PositionStatus.OPEN:
            return TradeResult(
                success=False,
                order=None,
                message="Cannot sell: no open position"
            )
        
        try:
            quantity = self._current_position.quantity
            
            # Place the sell order
            order = self.place_market_order(symbol, 'SELL', quantity)
            
            # Calculate P&L
            pnl = (signal.price - self._current_position.entry_price) * quantity
            
            # Update risk manager with P&L
            self.risk_manager.update_daily_pnl(pnl)
            
            # Close position
            self._current_position.status = PositionStatus.CLOSED
            self._current_position.unrealized_pnl = pnl
            
            self.logger.info(f"SELL executed: {quantity:.8f} {symbol} @ ${signal.price:.2f}, "
                           f"P&L: ${pnl:.2f}")
            
            # Clear current position
            closed_position = self._current_position
            self._current_position = None
            
            return TradeResult(
                success=True,
                order=order,
                message=f"SELL order executed successfully, P&L: ${pnl:.2f}",
                executed_quantity=quantity,
                executed_price=signal.price
            )
            
        except InsufficientBalanceError as e:
            self.logger.warning(f"Insufficient balance for sell: {e}")
            return TradeResult(
                success=False,
                order=None,
                message=str(e)
            )
        except Exception as e:
            self.logger.error(f"Sell execution failed: {e}")
            return TradeResult(
                success=False,
                order=None,
                message=f"Sell execution error: {e}"
            )

    def confirm_order_execution(self, order_id: str, symbol: str) -> Tuple[bool, OrderStatus]:
        """
        Confirm order execution status.
        
        Args:
            order_id: Order ID to check
            symbol: Trading pair symbol
            
        Returns:
            Tuple of (is_filled, order_status)
        """
        try:
            order_status = self.api_client.get_order_status(symbol, int(order_id))
            
            status_str = order_status.get('status', 'UNKNOWN')
            
            if status_str == 'FILLED':
                return True, OrderStatus.FILLED
            elif status_str == 'PARTIALLY_FILLED':
                return False, OrderStatus.PARTIALLY_FILLED
            elif status_str == 'CANCELLED':
                return False, OrderStatus.CANCELLED
            elif status_str == 'REJECTED':
                return False, OrderStatus.REJECTED
            else:
                return False, OrderStatus.NEW
                
        except BinanceClientError as e:
            self.logger.error(f"Failed to confirm order status: {e}")
            return False, OrderStatus.NEW
    
    def get_current_position(self) -> Optional[Position]:
        """
        Get the current open position.
        
        Returns:
            Current position or None if no position
        """
        return self._current_position
    
    def has_open_position(self) -> bool:
        """
        Check if there is an open position.
        
        Returns:
            True if there is an open position
        """
        return (self._current_position is not None and 
                self._current_position.status == PositionStatus.OPEN)
    
    def get_order_history(self) -> list:
        """
        Get order history.
        
        Returns:
            List of executed orders
        """
        return self._order_history.copy()
    
    def check_stop_loss(self, current_price: float) -> Optional[TradeResult]:
        """
        Check if stop loss should be triggered.
        
        Args:
            current_price: Current market price
            
        Returns:
            TradeResult if stop loss triggered, None otherwise
        """
        if not self.has_open_position():
            return None
        
        position = self._current_position
        
        # Check if stop loss should trigger
        if self.risk_manager.should_place_stop_loss(
            position.entry_price, current_price, SignalType.BUY
        ):
            self.logger.warning(f"Stop loss triggered at ${current_price:.2f}")
            
            # Create a sell signal for stop loss
            stop_loss_signal = Signal(
                signal_type=SignalType.SELL,
                timestamp=datetime.now(),
                price=current_price,
                confidence=1.0,
                metadata={'reason': 'stop_loss'}
            )
            
            return self._execute_sell_signal(stop_loss_signal, position.symbol)
        
        return None
    
    def _get_base_asset(self, symbol: str) -> str:
        """Extract base asset from symbol (e.g., 'BTC' from 'BTCUSDT')."""
        # Common quote assets
        quote_assets = ['USDT', 'BUSD', 'USDC', 'BTC', 'ETH', 'BNB']
        
        for quote in quote_assets:
            if symbol.endswith(quote):
                return symbol[:-len(quote)]
        
        # Default: assume last 4 characters are quote asset
        return symbol[:-4]
    
    def _get_quote_asset(self, symbol: str) -> str:
        """Extract quote asset from symbol (e.g., 'USDT' from 'BTCUSDT')."""
        # Common quote assets
        quote_assets = ['USDT', 'BUSD', 'USDC', 'BTC', 'ETH', 'BNB']
        
        for quote in quote_assets:
            if symbol.endswith(quote):
                return quote
        
        # Default: assume last 4 characters are quote asset
        return symbol[-4:]
    
    def _create_order_from_response(self, response: Dict[str, Any], symbol: str,
                                   side: str, quantity: float) -> Order:
        """Create Order object from API response."""
        # Handle testnet response (may be empty for test orders)
        if not response:
            # For testnet, create a mock order
            return Order(
                order_id=f"TEST_{datetime.now().timestamp()}",
                symbol=symbol,
                side=side,
                order_type='MARKET',
                quantity=quantity,
                status=OrderStatus.FILLED,
                timestamp=datetime.now()
            )
        
        # Parse real order response
        order_id = str(response.get('orderId', response.get('clientOrderId', 'UNKNOWN')))
        status_str = response.get('status', 'FILLED')
        
        status_map = {
            'NEW': OrderStatus.NEW,
            'FILLED': OrderStatus.FILLED,
            'PARTIALLY_FILLED': OrderStatus.PARTIALLY_FILLED,
            'CANCELLED': OrderStatus.CANCELLED,
            'REJECTED': OrderStatus.REJECTED
        }
        
        return Order(
            order_id=order_id,
            symbol=symbol,
            side=side,
            order_type='MARKET',
            quantity=float(response.get('executedQty', quantity)),
            price=float(response.get('price', 0)) if response.get('price') else None,
            status=status_map.get(status_str, OrderStatus.NEW),
            timestamp=datetime.now()
        )
    
    def set_position(self, position: Optional[Position]) -> None:
        """
        Set the current position (for recovery/testing).
        
        Args:
            position: Position to set, or None to clear
        """
        self._current_position = position
        if position:
            self.logger.info(f"Position set: {position.side} {position.quantity:.8f} {position.symbol}")
        else:
            self.logger.info("Position cleared")
    
    def get_execution_stats(self) -> Dict[str, Any]:
        """
        Get execution statistics.
        
        Returns:
            Dictionary with execution statistics
        """
        total_orders = len(self._order_history)
        buy_orders = sum(1 for o in self._order_history if o.side == 'BUY')
        sell_orders = sum(1 for o in self._order_history if o.side == 'SELL')
        
        return {
            'total_orders': total_orders,
            'buy_orders': buy_orders,
            'sell_orders': sell_orders,
            'has_open_position': self.has_open_position(),
            'current_position': self._current_position.symbol if self._current_position else None
        }
