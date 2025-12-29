"""
Strategy engine for the crypto trading bot.

This module implements the moving average crossover strategy for generating
buy and sell signals based on technical analysis.
"""

import pandas as pd
import numpy as np
from typing import List, Optional, Tuple, Dict, Any
from datetime import datetime

from crypto_trading_bot.models.market_data import Signal, SignalType, Kline
from crypto_trading_bot.utils.logger import get_logger


class StrategyError(Exception):
    """Base exception for strategy errors."""
    pass


class InsufficientDataError(StrategyError):
    """Exception raised when insufficient data is available for calculations."""
    pass


class MovingAverageStrategy:
    """
    Moving average crossover strategy implementation.
    
    Generates buy/sell signals based on short-term and long-term moving average
    crossovers. Uses simple moving averages (SMA) for signal generation.
    """
    
    def __init__(self, short_period: int = 20, long_period: int = 50):
        """
        Initialize the moving average strategy.
        
        Args:
            short_period: Period for short-term moving average (default: 20)
            long_period: Period for long-term moving average (default: 50)
        """
        if short_period <= 0 or long_period <= 0:
            raise ValueError("Moving average periods must be positive")
        
        if short_period >= long_period:
            raise ValueError("Short period must be less than long period")
        
        self.short_period = short_period
        self.long_period = long_period
        self.logger = get_logger(__name__)
        
        # Signal state tracking
        self._last_signal_type: Optional[SignalType] = None
        self._last_signal_time: Optional[datetime] = None
        
        # Moving average history for crossover detection
        self._ma_history: List[Tuple[float, float]] = []  # (short_ma, long_ma)
        
        self.logger.info(f"Initialized MovingAverageStrategy (short: {short_period}, long: {long_period})")
    
    def calculate_moving_averages(self, prices: List[float]) -> Tuple[float, float]:
        """
        Calculate short-term and long-term moving averages.
        
        Args:
            prices: List of prices in chronological order
            
        Returns:
            Tuple of (short_ma, long_ma)
            
        Raises:
            InsufficientDataError: If not enough data for calculations
            StrategyError: If calculation fails
        """
        if not prices:
            raise InsufficientDataError("No price data provided")
        
        if len(prices) < self.long_period:
            raise InsufficientDataError(
                f"Insufficient data: need {self.long_period} prices, got {len(prices)}"
            )
        
        try:
            # Convert to pandas Series for efficient calculation
            price_series = pd.Series(prices)
            
            # Calculate moving averages
            short_ma = price_series.rolling(window=self.short_period).mean().iloc[-1]
            long_ma = price_series.rolling(window=self.long_period).mean().iloc[-1]
            
            # Validate results
            if pd.isna(short_ma) or pd.isna(long_ma):
                raise StrategyError("Moving average calculation resulted in NaN")
            
            if short_ma <= 0 or long_ma <= 0:
                raise StrategyError("Moving averages must be positive")
            
            return float(short_ma), float(long_ma)
            
        except Exception as e:
            if isinstance(e, (InsufficientDataError, StrategyError)):
                raise
            raise StrategyError(f"Failed to calculate moving averages: {e}")
    
    def generate_signal(self, prices: List[float], current_price: float, timestamp: Optional[datetime] = None) -> Signal:
        """
        Generate trading signal based on moving average crossover.
        
        Args:
            prices: Historical prices in chronological order
            current_price: Current market price
            timestamp: Signal timestamp (uses current time if None)
            
        Returns:
            Trading signal
            
        Raises:
            InsufficientDataError: If not enough data for signal generation
            StrategyError: If signal generation fails
        """
        if timestamp is None:
            timestamp = datetime.now()
        
        try:
            # Check data sufficiency
            if not self.has_sufficient_data(len(prices)):
                return Signal(
                    signal_type=SignalType.HOLD,
                    timestamp=timestamp,
                    price=current_price,
                    confidence=0.0,
                    metadata={'reason': 'insufficient_data', 'data_length': len(prices)}
                )
            
            # Calculate current moving averages
            current_short_ma, current_long_ma = self.calculate_moving_averages(prices)
            
            # Store current MAs in history
            self._ma_history.append((current_short_ma, current_long_ma))
            
            # Keep only recent history (last 10 periods for crossover detection)
            if len(self._ma_history) > 10:
                self._ma_history = self._ma_history[-10:]
            
            # Need at least 2 periods to detect crossover
            if len(self._ma_history) < 2:
                return Signal(
                    signal_type=SignalType.HOLD,
                    timestamp=timestamp,
                    price=current_price,
                    confidence=0.0,
                    metadata={'reason': 'insufficient_history', 'history_length': len(self._ma_history)}
                )
            
            # Get previous moving averages
            prev_short_ma, prev_long_ma = self._ma_history[-2]
            
            # Detect crossover
            signal_type = self._detect_crossover(
                current_short_ma, current_long_ma,
                prev_short_ma, prev_long_ma
            )
            
            # Prevent duplicate signals
            if signal_type != SignalType.HOLD and signal_type == self._last_signal_type:
                return Signal(
                    signal_type=SignalType.HOLD,
                    timestamp=timestamp,
                    price=current_price,
                    confidence=0.0,
                    metadata={'reason': 'duplicate_signal', 'last_signal': signal_type.value}
                )
            
            # Calculate confidence based on MA separation
            confidence = self._calculate_confidence(current_short_ma, current_long_ma)
            
            # Update signal state
            if signal_type != SignalType.HOLD:
                self._last_signal_type = signal_type
                self._last_signal_time = timestamp
            
            # Create signal with metadata
            metadata = {
                'short_ma': current_short_ma,
                'long_ma': current_long_ma,
                'prev_short_ma': prev_short_ma,
                'prev_long_ma': prev_long_ma,
                'short_period': self.short_period,
                'long_period': self.long_period
            }
            
            signal = Signal(
                signal_type=signal_type,
                timestamp=timestamp,
                price=current_price,
                confidence=confidence,
                metadata=metadata
            )
            
            if signal_type != SignalType.HOLD:
                self.logger.info(f"Generated {signal_type.value} signal at {current_price:.2f} (confidence: {confidence:.2f})")
            
            return signal
            
        except Exception as e:
            if isinstance(e, (InsufficientDataError, StrategyError)):
                raise
            raise StrategyError(f"Failed to generate signal: {e}")
    
    def _detect_crossover(self, current_short_ma: float, current_long_ma: float,
                         prev_short_ma: float, prev_long_ma: float) -> SignalType:
        """
        Detect moving average crossover.
        
        Args:
            current_short_ma: Current short-term MA
            current_long_ma: Current long-term MA
            prev_short_ma: Previous short-term MA
            prev_long_ma: Previous long-term MA
            
        Returns:
            Signal type based on crossover detection
        """
        # Check for bullish crossover (short MA crosses above long MA)
        if prev_short_ma <= prev_long_ma and current_short_ma > current_long_ma:
            return SignalType.BUY
        
        # Check for bearish crossover (short MA crosses below long MA)
        if prev_short_ma >= prev_long_ma and current_short_ma < current_long_ma:
            return SignalType.SELL
        
        return SignalType.HOLD
    
    def _calculate_confidence(self, short_ma: float, long_ma: float) -> float:
        """
        Calculate signal confidence based on MA separation.
        
        Args:
            short_ma: Short-term moving average
            long_ma: Long-term moving average
            
        Returns:
            Confidence score between 0 and 1
        """
        # Calculate percentage separation between MAs
        separation_percent = abs(short_ma - long_ma) / long_ma * 100
        
        # Map separation to confidence (0.1% = 0.5 confidence, 1% = 1.0 confidence)
        confidence = min(separation_percent / 1.0, 1.0)
        confidence = max(confidence, 0.1)  # Minimum confidence
        
        return confidence
    
    def has_sufficient_data(self, data_length: int) -> bool:
        """
        Check if there is sufficient data for signal generation.
        
        Args:
            data_length: Length of available price data
            
        Returns:
            True if sufficient data is available
        """
        return data_length >= self.long_period
    
    def process_klines(self, klines: List[Kline]) -> Signal:
        """
        Process kline data and generate signal.
        
        Args:
            klines: List of kline data in chronological order
            
        Returns:
            Trading signal
        """
        if not klines:
            raise InsufficientDataError("No kline data provided")
        
        # Extract close prices
        prices = [kline.close_price for kline in klines]
        
        # Use the latest kline for current price and timestamp
        latest_kline = klines[-1]
        current_price = latest_kline.close_price
        timestamp = datetime.fromtimestamp(latest_kline.close_time / 1000)
        
        return self.generate_signal(prices, current_price, timestamp)
    
    def get_strategy_state(self) -> Dict[str, Any]:
        """
        Get current strategy state.
        
        Returns:
            Dictionary with strategy state information
        """
        return {
            'short_period': self.short_period,
            'long_period': self.long_period,
            'last_signal_type': self._last_signal_type.value if self._last_signal_type else None,
            'last_signal_time': self._last_signal_time.isoformat() if self._last_signal_time else None,
            'ma_history_length': len(self._ma_history),
            'current_ma': self._ma_history[-1] if self._ma_history else None
        }
    
    def reset_state(self) -> None:
        """Reset strategy state (useful for backtesting or restarting)."""
        self._last_signal_type = None
        self._last_signal_time = None
        self._ma_history.clear()
        self.logger.info("Strategy state reset")
    
    def get_moving_averages_from_prices(self, prices: List[float]) -> List[Tuple[Optional[float], Optional[float]]]:
        """
        Calculate moving averages for all valid periods in price data.
        
        Args:
            prices: List of prices in chronological order
            
        Returns:
            List of (short_ma, long_ma) tuples, with None for insufficient data periods
        """
        if not prices:
            return []
        
        result = []
        price_series = pd.Series(prices)
        
        short_ma_series = price_series.rolling(window=self.short_period).mean()
        long_ma_series = price_series.rolling(window=self.long_period).mean()
        
        for i in range(len(prices)):
            if i < self.long_period - 1:
                result.append((None, None))
            else:
                short_ma = short_ma_series.iloc[i]
                long_ma = long_ma_series.iloc[i]
                
                if pd.isna(short_ma) or pd.isna(long_ma):
                    result.append((None, None))
                else:
                    result.append((float(short_ma), float(long_ma)))
        
        return result