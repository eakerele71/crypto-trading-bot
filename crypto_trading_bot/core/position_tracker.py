"""
Position tracking system for the crypto trading bot.

This module implements position state management, P&L calculations,
and position persistence for recovery after unexpected shutdowns.
"""

import json
import os
from typing import Dict, Any, Optional, List
from datetime import datetime
from dataclasses import dataclass, asdict
from pathlib import Path

from crypto_trading_bot.models.market_data import Position, PositionStatus, Order, OrderStatus
from crypto_trading_bot.utils.logger import get_logger


class PositionTrackerError(Exception):
    """Base exception for position tracker errors."""
    pass


class PositionPersistenceError(PositionTrackerError):
    """Exception raised for persistence-related errors."""
    pass


@dataclass
class TradeRecord:
    """Record of a completed trade."""
    trade_id: str
    symbol: str
    side: str  # BUY or SELL
    entry_price: float
    exit_price: Optional[float]
    quantity: float
    entry_time: datetime
    exit_time: Optional[datetime]
    pnl: float
    pnl_percent: float
    status: str  # OPEN, CLOSED, STOPPED_OUT
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'trade_id': self.trade_id,
            'symbol': self.symbol,
            'side': self.side,
            'entry_price': self.entry_price,
            'exit_price': self.exit_price,
            'quantity': self.quantity,
            'entry_time': self.entry_time.isoformat() if self.entry_time else None,
            'exit_time': self.exit_time.isoformat() if self.exit_time else None,
            'pnl': self.pnl,
            'pnl_percent': self.pnl_percent,
            'status': self.status
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TradeRecord':
        """Create from dictionary."""
        return cls(
            trade_id=data['trade_id'],
            symbol=data['symbol'],
            side=data['side'],
            entry_price=data['entry_price'],
            exit_price=data.get('exit_price'),
            quantity=data['quantity'],
            entry_time=datetime.fromisoformat(data['entry_time']) if data.get('entry_time') else datetime.now(),
            exit_time=datetime.fromisoformat(data['exit_time']) if data.get('exit_time') else None,
            pnl=data.get('pnl', 0.0),
            pnl_percent=data.get('pnl_percent', 0.0),
            status=data.get('status', 'OPEN')
        )


@dataclass
class PositionState:
    """Complete state of position tracking for persistence."""
    current_position: Optional[Dict[str, Any]]
    trade_history: List[Dict[str, Any]]
    total_pnl: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    last_updated: str
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'current_position': self.current_position,
            'trade_history': self.trade_history,
            'total_pnl': self.total_pnl,
            'total_trades': self.total_trades,
            'winning_trades': self.winning_trades,
            'losing_trades': self.losing_trades,
            'last_updated': self.last_updated
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'PositionState':
        """Create from dictionary."""
        return cls(
            current_position=data.get('current_position'),
            trade_history=data.get('trade_history', []),
            total_pnl=data.get('total_pnl', 0.0),
            total_trades=data.get('total_trades', 0),
            winning_trades=data.get('winning_trades', 0),
            losing_trades=data.get('losing_trades', 0),
            last_updated=data.get('last_updated', datetime.now().isoformat())
        )


class PositionTracker:
    """
    Position tracking system for the crypto trading bot.
    
    Manages position state, calculates P&L, maintains trade history,
    and provides persistence for recovery after unexpected shutdowns.
    """
    
    def __init__(self, persistence_file: Optional[str] = None):
        """
        Initialize the position tracker.
        
        Args:
            persistence_file: Path to file for state persistence (optional)
        """
        self.logger = get_logger(__name__)
        self.persistence_file = persistence_file
        
        # Current position
        self._current_position: Optional[Position] = None
        self._current_trade_id: Optional[str] = None
        
        # Trade history
        self._trade_history: List[TradeRecord] = []
        
        # Statistics
        self._total_pnl: float = 0.0
        self._total_trades: int = 0
        self._winning_trades: int = 0
        self._losing_trades: int = 0
        
        # Try to load persisted state
        if persistence_file:
            self._load_state()
        
        self.logger.info("PositionTracker initialized")

    def open_position(self, symbol: str, side: str, entry_price: float,
                     quantity: float, stop_loss_price: Optional[float] = None) -> Position:
        """
        Open a new position.
        
        Args:
            symbol: Trading pair symbol
            side: Position side ('LONG' or 'SHORT')
            entry_price: Entry price
            quantity: Position quantity
            stop_loss_price: Stop loss price (optional)
            
        Returns:
            Created Position object
            
        Raises:
            PositionTrackerError: If position already exists
        """
        if self._current_position is not None:
            raise PositionTrackerError("Cannot open position: position already exists")
        
        # Generate trade ID
        self._current_trade_id = f"TRADE_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{symbol}"
        
        # Create position
        self._current_position = Position(
            symbol=symbol,
            side=side,
            entry_price=entry_price,
            quantity=quantity,
            entry_time=datetime.now(),
            stop_loss_price=stop_loss_price,
            unrealized_pnl=0.0,
            status=PositionStatus.OPEN
        )
        
        # Create trade record
        trade_record = TradeRecord(
            trade_id=self._current_trade_id,
            symbol=symbol,
            side=side,
            entry_price=entry_price,
            exit_price=None,
            quantity=quantity,
            entry_time=datetime.now(),
            exit_time=None,
            pnl=0.0,
            pnl_percent=0.0,
            status='OPEN'
        )
        self._trade_history.append(trade_record)
        
        self.logger.info(f"Position opened: {side} {quantity:.8f} {symbol} @ ${entry_price:.2f}")
        
        # Persist state
        self._save_state()
        
        return self._current_position
    
    def close_position(self, exit_price: float, reason: str = 'signal') -> TradeRecord:
        """
        Close the current position.
        
        Args:
            exit_price: Exit price
            reason: Reason for closing ('signal', 'stop_loss', 'manual')
            
        Returns:
            TradeRecord with final P&L
            
        Raises:
            PositionTrackerError: If no position exists
        """
        if self._current_position is None:
            raise PositionTrackerError("Cannot close position: no position exists")
        
        position = self._current_position
        
        # Calculate P&L
        if position.side == 'LONG':
            pnl = (exit_price - position.entry_price) * position.quantity
        else:  # SHORT
            pnl = (position.entry_price - exit_price) * position.quantity
        
        pnl_percent = (pnl / (position.entry_price * position.quantity)) * 100
        
        # Update statistics
        self._total_pnl += pnl
        self._total_trades += 1
        if pnl > 0:
            self._winning_trades += 1
        else:
            self._losing_trades += 1
        
        # Update trade record
        status = 'STOPPED_OUT' if reason == 'stop_loss' else 'CLOSED'
        
        # Find and update the trade record
        for trade in self._trade_history:
            if trade.trade_id == self._current_trade_id:
                trade.exit_price = exit_price
                trade.exit_time = datetime.now()
                trade.pnl = pnl
                trade.pnl_percent = pnl_percent
                trade.status = status
                break
        
        # Create final trade record for return
        final_record = TradeRecord(
            trade_id=self._current_trade_id,
            symbol=position.symbol,
            side=position.side,
            entry_price=position.entry_price,
            exit_price=exit_price,
            quantity=position.quantity,
            entry_time=position.entry_time,
            exit_time=datetime.now(),
            pnl=pnl,
            pnl_percent=pnl_percent,
            status=status
        )
        
        self.logger.info(f"Position closed: {position.side} {position.quantity:.8f} {position.symbol} "
                        f"@ ${exit_price:.2f}, P&L: ${pnl:.2f} ({pnl_percent:.2f}%)")
        
        # Clear current position
        self._current_position = None
        self._current_trade_id = None
        
        # Persist state
        self._save_state()
        
        return final_record
    
    def update_unrealized_pnl(self, current_price: float) -> float:
        """
        Update unrealized P&L for current position.
        
        Args:
            current_price: Current market price
            
        Returns:
            Unrealized P&L
        """
        if self._current_position is None:
            return 0.0
        
        position = self._current_position
        
        if position.side == 'LONG':
            unrealized_pnl = (current_price - position.entry_price) * position.quantity
        else:  # SHORT
            unrealized_pnl = (position.entry_price - current_price) * position.quantity
        
        position.unrealized_pnl = unrealized_pnl
        
        return unrealized_pnl
    
    def get_current_position(self) -> Optional[Position]:
        """Get the current open position."""
        return self._current_position
    
    def has_open_position(self) -> bool:
        """Check if there is an open position."""
        return self._current_position is not None
    
    def get_trade_history(self, limit: Optional[int] = None) -> List[TradeRecord]:
        """
        Get trade history.
        
        Args:
            limit: Maximum number of trades to return (most recent first)
            
        Returns:
            List of trade records
        """
        if limit:
            return self._trade_history[-limit:]
        return self._trade_history.copy()
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        Get trading statistics.
        
        Returns:
            Dictionary with trading statistics
        """
        win_rate = (self._winning_trades / self._total_trades * 100) if self._total_trades > 0 else 0.0
        
        # Calculate average P&L
        closed_trades = [t for t in self._trade_history if t.status in ['CLOSED', 'STOPPED_OUT']]
        avg_pnl = sum(t.pnl for t in closed_trades) / len(closed_trades) if closed_trades else 0.0
        
        # Calculate max drawdown
        max_drawdown = self._calculate_max_drawdown()
        
        return {
            'total_pnl': self._total_pnl,
            'total_trades': self._total_trades,
            'winning_trades': self._winning_trades,
            'losing_trades': self._losing_trades,
            'win_rate': win_rate,
            'average_pnl': avg_pnl,
            'max_drawdown': max_drawdown,
            'has_open_position': self.has_open_position(),
            'current_unrealized_pnl': self._current_position.unrealized_pnl if self._current_position else 0.0
        }
    
    def _calculate_max_drawdown(self) -> float:
        """Calculate maximum drawdown from trade history."""
        if not self._trade_history:
            return 0.0
        
        cumulative_pnl = 0.0
        peak_pnl = 0.0
        max_drawdown = 0.0
        
        for trade in self._trade_history:
            if trade.status in ['CLOSED', 'STOPPED_OUT']:
                cumulative_pnl += trade.pnl
                peak_pnl = max(peak_pnl, cumulative_pnl)
                drawdown = peak_pnl - cumulative_pnl
                max_drawdown = max(max_drawdown, drawdown)
        
        return max_drawdown

    def _save_state(self) -> None:
        """Save current state to persistence file."""
        if not self.persistence_file:
            return
        
        try:
            # Convert current position to dict
            current_pos_dict = None
            if self._current_position:
                current_pos_dict = {
                    'symbol': self._current_position.symbol,
                    'side': self._current_position.side,
                    'entry_price': self._current_position.entry_price,
                    'quantity': self._current_position.quantity,
                    'entry_time': self._current_position.entry_time.isoformat(),
                    'stop_loss_price': self._current_position.stop_loss_price,
                    'unrealized_pnl': self._current_position.unrealized_pnl,
                    'status': self._current_position.status.value,
                    'trade_id': self._current_trade_id
                }
            
            # Create state object
            state = PositionState(
                current_position=current_pos_dict,
                trade_history=[t.to_dict() for t in self._trade_history],
                total_pnl=self._total_pnl,
                total_trades=self._total_trades,
                winning_trades=self._winning_trades,
                losing_trades=self._losing_trades,
                last_updated=datetime.now().isoformat()
            )
            
            # Ensure directory exists
            Path(self.persistence_file).parent.mkdir(parents=True, exist_ok=True)
            
            # Write to file
            with open(self.persistence_file, 'w') as f:
                json.dump(state.to_dict(), f, indent=2)
            
            self.logger.debug(f"State saved to {self.persistence_file}")
            
        except Exception as e:
            self.logger.error(f"Failed to save state: {e}")
            raise PositionPersistenceError(f"Failed to save state: {e}")
    
    def _load_state(self) -> None:
        """Load state from persistence file."""
        if not self.persistence_file or not os.path.exists(self.persistence_file):
            return
        
        try:
            with open(self.persistence_file, 'r') as f:
                data = json.load(f)
            
            state = PositionState.from_dict(data)
            
            # Restore current position
            if state.current_position:
                pos_data = state.current_position
                self._current_position = Position(
                    symbol=pos_data['symbol'],
                    side=pos_data['side'],
                    entry_price=pos_data['entry_price'],
                    quantity=pos_data['quantity'],
                    entry_time=datetime.fromisoformat(pos_data['entry_time']),
                    stop_loss_price=pos_data.get('stop_loss_price'),
                    unrealized_pnl=pos_data.get('unrealized_pnl', 0.0),
                    status=PositionStatus(pos_data.get('status', 'OPEN'))
                )
                self._current_trade_id = pos_data.get('trade_id')
            
            # Restore trade history
            self._trade_history = [TradeRecord.from_dict(t) for t in state.trade_history]
            
            # Restore statistics
            self._total_pnl = state.total_pnl
            self._total_trades = state.total_trades
            self._winning_trades = state.winning_trades
            self._losing_trades = state.losing_trades
            
            self.logger.info(f"State loaded from {self.persistence_file}")
            self.logger.info(f"Restored {len(self._trade_history)} trades, "
                           f"total P&L: ${self._total_pnl:.2f}")
            
            if self._current_position:
                self.logger.info(f"Restored open position: {self._current_position.side} "
                               f"{self._current_position.quantity:.8f} {self._current_position.symbol}")
            
        except Exception as e:
            self.logger.error(f"Failed to load state: {e}")
            # Don't raise - just start fresh
    
    def get_state(self) -> PositionState:
        """
        Get current state for persistence or inspection.
        
        Returns:
            PositionState object
        """
        current_pos_dict = None
        if self._current_position:
            current_pos_dict = {
                'symbol': self._current_position.symbol,
                'side': self._current_position.side,
                'entry_price': self._current_position.entry_price,
                'quantity': self._current_position.quantity,
                'entry_time': self._current_position.entry_time.isoformat(),
                'stop_loss_price': self._current_position.stop_loss_price,
                'unrealized_pnl': self._current_position.unrealized_pnl,
                'status': self._current_position.status.value,
                'trade_id': self._current_trade_id
            }
        
        return PositionState(
            current_position=current_pos_dict,
            trade_history=[t.to_dict() for t in self._trade_history],
            total_pnl=self._total_pnl,
            total_trades=self._total_trades,
            winning_trades=self._winning_trades,
            losing_trades=self._losing_trades,
            last_updated=datetime.now().isoformat()
        )
    
    def restore_state(self, state: PositionState) -> None:
        """
        Restore state from a PositionState object.
        
        Args:
            state: PositionState to restore
        """
        # Restore current position
        if state.current_position:
            pos_data = state.current_position
            self._current_position = Position(
                symbol=pos_data['symbol'],
                side=pos_data['side'],
                entry_price=pos_data['entry_price'],
                quantity=pos_data['quantity'],
                entry_time=datetime.fromisoformat(pos_data['entry_time']),
                stop_loss_price=pos_data.get('stop_loss_price'),
                unrealized_pnl=pos_data.get('unrealized_pnl', 0.0),
                status=PositionStatus(pos_data.get('status', 'OPEN'))
            )
            self._current_trade_id = pos_data.get('trade_id')
        else:
            self._current_position = None
            self._current_trade_id = None
        
        # Restore trade history
        self._trade_history = [TradeRecord.from_dict(t) for t in state.trade_history]
        
        # Restore statistics
        self._total_pnl = state.total_pnl
        self._total_trades = state.total_trades
        self._winning_trades = state.winning_trades
        self._losing_trades = state.losing_trades
        
        self.logger.info("State restored from PositionState object")
    
    def clear_history(self) -> None:
        """Clear trade history and reset statistics."""
        self._trade_history = []
        self._total_pnl = 0.0
        self._total_trades = 0
        self._winning_trades = 0
        self._losing_trades = 0
        
        self._save_state()
        self.logger.info("Trade history cleared")
    
    def load_state(self) -> None:
        """Public method to load state from persistence file."""
        self._load_state()
    
    def save_state(self) -> None:
        """Public method to save state to persistence file."""
        self._save_state()
    
    def set_position(self, position: Optional[Position], trade_id: Optional[str] = None) -> None:
        """
        Set the current position directly (for testing/recovery).
        
        Args:
            position: Position to set, or None to clear
            trade_id: Trade ID for the position
        """
        self._current_position = position
        self._current_trade_id = trade_id
        
        if position:
            self.logger.info(f"Position set: {position.side} {position.quantity:.8f} {position.symbol}")
        else:
            self.logger.info("Position cleared")
        
        self._save_state()
    
    def update_position(self, position: Position) -> None:
        """
        Update the current position.
        
        Args:
            position: Updated position data
        """
        self._current_position = position
        self._save_state()
        self.logger.debug(f"Position updated: {position.side} {position.quantity:.8f} {position.symbol}")
    
    def get_open_positions(self) -> List[Position]:
        """
        Get list of open positions.
        
        Returns:
            List containing current position if exists, empty list otherwise
        """
        if self._current_position is not None:
            return [self._current_position]
        return []
