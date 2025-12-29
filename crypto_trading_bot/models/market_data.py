"""
Data models for market data and trading signals.

This module defines the data structures used throughout the trading bot
for representing market data, trading signals, positions, and orders.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Dict, Any, List
from enum import Enum


@dataclass
class Kline:
    """
    Candlestick (Kline) data structure.
    
    Represents OHLCV data for a specific time period.
    """
    open_time: int          # Open time as timestamp
    open_price: float       # Open price
    high_price: float       # High price
    low_price: float        # Low price
    close_price: float      # Close price
    volume: float           # Volume
    close_time: int         # Close time as timestamp
    quote_asset_volume: float    # Quote asset volume
    number_of_trades: int   # Number of trades
    
    def __post_init__(self):
        """Validate kline data after initialization."""
        if self.open_time >= self.close_time:
            raise ValueError("Open time must be before close time")
        
        if any(price <= 0 for price in [self.open_price, self.high_price, self.low_price, self.close_price]):
            raise ValueError("All prices must be positive")
        
        if self.high_price < max(self.open_price, self.close_price):
            raise ValueError("High price must be >= max(open, close)")
        
        if self.low_price > min(self.open_price, self.close_price):
            raise ValueError("Low price must be <= min(open, close)")
        
        if self.volume < 0:
            raise ValueError("Volume must be non-negative")
    
    @classmethod
    def from_binance_data(cls, binance_kline: List) -> 'Kline':
        """
        Create Kline from Binance API kline data.
        
        Args:
            binance_kline: List of kline data from Binance API
            
        Returns:
            Kline instance
        """
        if len(binance_kline) < 9:
            raise ValueError("Invalid Binance kline data: insufficient fields")
        
        return cls(
            open_time=int(binance_kline[0]),
            open_price=float(binance_kline[1]),
            high_price=float(binance_kline[2]),
            low_price=float(binance_kline[3]),
            close_price=float(binance_kline[4]),
            volume=float(binance_kline[5]),
            close_time=int(binance_kline[6]),
            quote_asset_volume=float(binance_kline[7]),
            number_of_trades=int(binance_kline[8])
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            'open_time': self.open_time,
            'open_price': self.open_price,
            'high_price': self.high_price,
            'low_price': self.low_price,
            'close_price': self.close_price,
            'volume': self.volume,
            'close_time': self.close_time,
            'quote_asset_volume': self.quote_asset_volume,
            'number_of_trades': self.number_of_trades
        }


class SignalType(Enum):
    """Trading signal types."""
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class Signal:
    """Trading signal data structure."""
    signal_type: SignalType
    timestamp: datetime
    price: float
    confidence: float = 1.0
    metadata: Optional[Dict[str, Any]] = None
    
    def __post_init__(self):
        """Validate signal data after initialization."""
        if self.price <= 0:
            raise ValueError("Price must be positive")
        
        if not 0 <= self.confidence <= 1:
            raise ValueError("Confidence must be between 0 and 1")
        
        if self.metadata is None:
            self.metadata = {}


class PositionStatus(Enum):
    """Position status types."""
    OPEN = "OPEN"
    CLOSED = "CLOSED"


@dataclass
class Position:
    """Trading position data structure."""
    symbol: str
    side: str  # LONG, SHORT
    entry_price: float
    quantity: float
    entry_time: datetime
    stop_loss_price: Optional[float] = None
    unrealized_pnl: float = 0.0
    status: PositionStatus = PositionStatus.OPEN
    
    def __post_init__(self):
        """Validate position data after initialization."""
        if self.entry_price <= 0:
            raise ValueError("Entry price must be positive")
        
        if self.quantity <= 0:
            raise ValueError("Quantity must be positive")
        
        if self.side not in ['LONG', 'SHORT']:
            raise ValueError("Side must be 'LONG' or 'SHORT'")
        
        if self.stop_loss_price is not None and self.stop_loss_price <= 0:
            raise ValueError("Stop loss price must be positive")


class OrderStatus(Enum):
    """Order status types."""
    NEW = "NEW"
    FILLED = "FILLED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


@dataclass
class Order:
    """Trading order data structure."""
    order_id: str
    symbol: str
    side: str  # BUY, SELL
    order_type: str  # MARKET, LIMIT
    quantity: float
    price: Optional[float] = None
    status: OrderStatus = OrderStatus.NEW
    timestamp: Optional[datetime] = None
    
    def __post_init__(self):
        """Validate order data after initialization."""
        if self.quantity <= 0:
            raise ValueError("Quantity must be positive")
        
        if self.side not in ['BUY', 'SELL']:
            raise ValueError("Side must be 'BUY' or 'SELL'")
        
        if self.order_type not in ['MARKET', 'LIMIT', 'STOP_LOSS', 'STOP_LOSS_LIMIT']:
            raise ValueError("Invalid order type")
        
        if self.order_type in ['LIMIT', 'STOP_LOSS_LIMIT'] and (self.price is None or self.price <= 0):
            raise ValueError("Price is required and must be positive for limit orders")
        
        if self.timestamp is None:
            self.timestamp = datetime.now()