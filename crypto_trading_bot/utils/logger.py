"""
Logging configuration and utilities for the crypto trading bot.

This module provides structured logging with different levels, file rotation,
separate log files for different log levels, and trading activity logging.
"""

import logging
import logging.handlers
import os
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, asdict


class TradingBotLogger:
    """
    Centralized logging configuration for the trading bot.
    
    Provides structured logging with different levels, file rotation,
    and separate log files for different log levels.
    """
    
    def __init__(self, log_dir: str = "logs", max_bytes: int = 10 * 1024 * 1024, backup_count: int = 5):
        """
        Initialize the logger with file rotation.
        
        Args:
            log_dir: Directory to store log files
            max_bytes: Maximum size of each log file before rotation (default: 10MB)
            backup_count: Number of backup files to keep
        """
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self._handlers: List[logging.Handler] = []
        
        # Configure root logger
        self._setup_loggers()
    
    def _setup_loggers(self) -> None:
        """Set up loggers with different levels and file handlers."""
        # Create formatters
        detailed_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s'
        )
        
        console_formatter = logging.Formatter(
            '%(asctime)s - %(levelname)s - %(message)s'
        )
        
        # Configure root logger
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.DEBUG)
        
        # Clear any existing handlers
        root_logger.handlers.clear()
        
        # Console handler for real-time status updates
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(console_formatter)
        root_logger.addHandler(console_handler)
        
        # File handlers for different log levels
        self._add_file_handler(root_logger, "all.log", logging.DEBUG, detailed_formatter)
        self._add_file_handler(root_logger, "info.log", logging.INFO, detailed_formatter)
        self._add_file_handler(root_logger, "warning.log", logging.WARNING, detailed_formatter)
        self._add_file_handler(root_logger, "error.log", logging.ERROR, detailed_formatter)
    
    def _add_file_handler(
        self, 
        logger: logging.Logger, 
        filename: str, 
        level: int, 
        formatter: logging.Formatter
    ) -> None:
        """Add a rotating file handler to the logger."""
        file_path = self.log_dir / filename
        handler = logging.handlers.RotatingFileHandler(
            file_path,
            maxBytes=self.max_bytes,
            backupCount=self.backup_count
        )
        handler.setLevel(level)
        handler.setFormatter(formatter)
        
        # Add filter to only log messages at the specified level and above
        if level > logging.DEBUG:
            handler.addFilter(lambda record: record.levelno >= level)
        
        logger.addHandler(handler)
        self._handlers.append(handler)
        self._handlers.append(handler)
    
    def close(self) -> None:
        """Close all handlers and release file locks."""
        root_logger = logging.getLogger()
        for handler in self._handlers:
            handler.close()
            root_logger.removeHandler(handler)
        self._handlers.clear()
    
    @staticmethod
    def get_logger(name: str) -> logging.Logger:
        """Get a logger instance for a specific module."""
        return logging.getLogger(name)


@dataclass
class TradingActivityLog:
    """Structured log entry for trading activities."""
    timestamp: str
    event_type: str  # SIGNAL, ORDER, TRADE, ERROR, METRIC
    symbol: Optional[str] = None
    side: Optional[str] = None
    price: Optional[float] = None
    quantity: Optional[float] = None
    pnl: Optional[float] = None
    message: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary, excluding None values."""
        return {k: v for k, v in asdict(self).items() if v is not None}
    
    def to_json(self) -> str:
        """Convert to JSON string."""
        return json.dumps(self.to_dict())


class TradingActivityLogger:
    """
    Specialized logger for trading activities.
    
    Provides structured logging for signals, orders, trades, and errors
    with JSON formatting for easy parsing and analysis.
    """
    
    def __init__(self, log_dir: str = "logs"):
        """
        Initialize the trading activity logger.
        
        Args:
            log_dir: Directory to store log files
        """
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)
        
        self.logger = logging.getLogger("trading_activity")
        self._handlers: List[logging.Handler] = []
        self._setup_trading_logger()
        
        # Performance metrics
        self._metrics: Dict[str, Any] = {
            'total_signals': 0,
            'buy_signals': 0,
            'sell_signals': 0,
            'total_orders': 0,
            'successful_orders': 0,
            'failed_orders': 0,
            'total_pnl': 0.0,
            'winning_trades': 0,
            'losing_trades': 0,
            'errors': 0
        }
    
    def _setup_trading_logger(self) -> None:
        """Set up the trading activity logger with JSON formatting."""
        # Create JSON formatter
        json_formatter = logging.Formatter('%(message)s')
        
        # Trading activity log file
        trading_log_path = self.log_dir / "trading_activity.log"
        handler = logging.handlers.RotatingFileHandler(
            trading_log_path,
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=10
        )
        handler.setLevel(logging.INFO)
        handler.setFormatter(json_formatter)
        
        self.logger.addHandler(handler)
        self.logger.setLevel(logging.INFO)
        self._handlers.append(handler)
    
    def close(self) -> None:
        """Close all handlers and release file locks."""
        for handler in self._handlers:
            handler.close()
            self.logger.removeHandler(handler)
        self._handlers.clear()
    
    def log_signal(self, signal_type: str, symbol: str, price: float,
                  confidence: float = 1.0, metadata: Optional[Dict] = None) -> None:
        """
        Log a trading signal.
        
        Args:
            signal_type: Type of signal (BUY, SELL, HOLD)
            symbol: Trading pair symbol
            price: Current price
            confidence: Signal confidence (0-1)
            metadata: Additional metadata
        """
        self._metrics['total_signals'] += 1
        if signal_type == 'BUY':
            self._metrics['buy_signals'] += 1
        elif signal_type == 'SELL':
            self._metrics['sell_signals'] += 1
        
        log_entry = TradingActivityLog(
            timestamp=datetime.now().isoformat(),
            event_type='SIGNAL',
            symbol=symbol,
            side=signal_type,
            price=price,
            message=f"Signal generated: {signal_type}",
            metadata={'confidence': confidence, **(metadata or {})}
        )
        
        self.logger.info(log_entry.to_json())
    
    def log_order(self, order_id: str, symbol: str, side: str, 
                 quantity: float, price: float, status: str,
                 metadata: Optional[Dict] = None) -> None:
        """
        Log an order execution.
        
        Args:
            order_id: Order ID
            symbol: Trading pair symbol
            side: Order side (BUY, SELL)
            quantity: Order quantity
            price: Order price
            status: Order status (FILLED, REJECTED, etc.)
            metadata: Additional metadata
        """
        self._metrics['total_orders'] += 1
        if status == 'FILLED':
            self._metrics['successful_orders'] += 1
        else:
            self._metrics['failed_orders'] += 1
        
        log_entry = TradingActivityLog(
            timestamp=datetime.now().isoformat(),
            event_type='ORDER',
            symbol=symbol,
            side=side,
            price=price,
            quantity=quantity,
            message=f"Order {order_id}: {status}",
            metadata={'order_id': order_id, 'status': status, **(metadata or {})}
        )
        
        self.logger.info(log_entry.to_json())
    
    def log_trade(self, symbol: str, side: str, entry_price: float,
                 exit_price: float, quantity: float, pnl: float,
                 metadata: Optional[Dict] = None) -> None:
        """
        Log a completed trade.
        
        Args:
            symbol: Trading pair symbol
            side: Trade side (LONG, SHORT)
            entry_price: Entry price
            exit_price: Exit price
            quantity: Trade quantity
            pnl: Profit/loss
            metadata: Additional metadata
        """
        self._metrics['total_pnl'] += pnl
        if pnl > 0:
            self._metrics['winning_trades'] += 1
        else:
            self._metrics['losing_trades'] += 1
        
        log_entry = TradingActivityLog(
            timestamp=datetime.now().isoformat(),
            event_type='TRADE',
            symbol=symbol,
            side=side,
            price=exit_price,
            quantity=quantity,
            pnl=pnl,
            message=f"Trade closed: {side} {symbol}, P&L: ${pnl:.2f}",
            metadata={
                'entry_price': entry_price,
                'exit_price': exit_price,
                'pnl_percent': (pnl / (entry_price * quantity)) * 100 if entry_price * quantity > 0 else 0,
                **(metadata or {})
            }
        )
        
        self.logger.info(log_entry.to_json())
    
    def log_error(self, error_type: str, message: str, 
                 symbol: Optional[str] = None,
                 metadata: Optional[Dict] = None) -> None:
        """
        Log an error.
        
        Args:
            error_type: Type of error
            message: Error message
            symbol: Related trading pair (optional)
            metadata: Additional metadata
        """
        self._metrics['errors'] += 1
        
        log_entry = TradingActivityLog(
            timestamp=datetime.now().isoformat(),
            event_type='ERROR',
            symbol=symbol,
            message=f"{error_type}: {message}",
            metadata={'error_type': error_type, **(metadata or {})}
        )
        
        self.logger.error(log_entry.to_json())
    
    def log_metric(self, metric_name: str, value: Any,
                  metadata: Optional[Dict] = None) -> None:
        """
        Log a performance metric.
        
        Args:
            metric_name: Name of the metric
            value: Metric value
            metadata: Additional metadata
        """
        log_entry = TradingActivityLog(
            timestamp=datetime.now().isoformat(),
            event_type='METRIC',
            message=f"{metric_name}: {value}",
            metadata={'metric_name': metric_name, 'value': value, **(metadata or {})}
        )
        
        self.logger.info(log_entry.to_json())
    
    def get_metrics(self) -> Dict[str, Any]:
        """
        Get current performance metrics.
        
        Returns:
            Dictionary with performance metrics
        """
        total_trades = self._metrics['winning_trades'] + self._metrics['losing_trades']
        win_rate = (self._metrics['winning_trades'] / total_trades * 100) if total_trades > 0 else 0.0
        
        return {
            **self._metrics,
            'win_rate': win_rate,
            'total_trades': total_trades
        }
    
    def log_metrics_summary(self) -> None:
        """Log a summary of all performance metrics."""
        metrics = self.get_metrics()
        
        log_entry = TradingActivityLog(
            timestamp=datetime.now().isoformat(),
            event_type='METRIC',
            message="Performance metrics summary",
            metadata=metrics
        )
        
        self.logger.info(log_entry.to_json())
    
    def reset_metrics(self) -> None:
        """Reset all performance metrics."""
        self._metrics = {
            'total_signals': 0,
            'buy_signals': 0,
            'sell_signals': 0,
            'total_orders': 0,
            'successful_orders': 0,
            'failed_orders': 0,
            'total_pnl': 0.0,
            'winning_trades': 0,
            'losing_trades': 0,
            'errors': 0
        }


# Global instances
_trading_bot_logger: Optional[TradingBotLogger] = None
_trading_activity_logger: Optional[TradingActivityLogger] = None


def setup_logging(log_dir: str = "logs") -> None:
    """
    Initialize logging for the entire application.
    
    Args:
        log_dir: Directory to store log files
    """
    global _trading_bot_logger, _trading_activity_logger
    _trading_bot_logger = TradingBotLogger(log_dir)
    _trading_activity_logger = TradingActivityLogger(log_dir)


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance for a specific module.
    
    Args:
        name: Name of the logger (typically __name__)
        
    Returns:
        Configured logger instance
    """
    return logging.getLogger(name)


def get_trading_activity_logger() -> TradingActivityLogger:
    """
    Get the trading activity logger instance.
    
    Returns:
        TradingActivityLogger instance
    """
    global _trading_activity_logger
    if _trading_activity_logger is None:
        _trading_activity_logger = TradingActivityLogger()
    return _trading_activity_logger