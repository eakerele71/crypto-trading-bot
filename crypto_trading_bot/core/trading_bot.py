"""
Main trading bot orchestrator for the crypto trading bot.

This module implements the main trading loop that coordinates all components:
market data collection, strategy execution, risk management, and trade execution.
"""

import time
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
from enum import Enum

from crypto_trading_bot.core.config_manager import ConfigManager
from crypto_trading_bot.core.binance_client import BinanceClient, BinanceClientError
from crypto_trading_bot.core.market_data_collector import MarketDataCollector
from crypto_trading_bot.core.strategy_engine import MovingAverageStrategy
from crypto_trading_bot.core.risk_manager import RiskManager
from crypto_trading_bot.core.trade_executor import TradeExecutor
from crypto_trading_bot.core.position_tracker import PositionTracker
from crypto_trading_bot.core.error_handler import (
    ErrorHandler, ConnectionRecovery, DataValidator,
    ErrorCategory, ErrorSeverity
)
from crypto_trading_bot.utils.logger import (
    get_logger, get_trading_activity_logger, setup_logging
)


class BotState(Enum):
    """Trading bot states."""
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"
    ERROR = "error"


class TradingBot:
    """
    Main trading bot orchestrator.
    
    Coordinates all components and manages the main trading loop.
    """
    
    def __init__(self, config_path: str = "config.yaml"):
        """
        Initialize the trading bot.
        
        Args:
            config_path: Path to configuration file
        """
        # Setup logging first
        setup_logging()
        self.logger = get_logger(__name__)
        self.activity_logger = get_trading_activity_logger()
        
        self.logger.info("Initializing TradingBot...")
        
        # Load configuration
        self.config_manager = ConfigManager(config_path)
        self.config = self.config_manager.load_config()
        
        # Get raw config dict for easier access
        self._raw_config = self._build_raw_config()
        
        # Initialize error handling
        self.error_handler = ErrorHandler(
            max_errors_per_hour=100,
            critical_error_threshold=5,
            shutdown_callback=self._graceful_shutdown
        )
        
        # Initialize components (will be set up in start())
        self.api_client: Optional[BinanceClient] = None
        self.market_data_collector: Optional[MarketDataCollector] = None
        self.strategy: Optional[MovingAverageStrategy] = None
        self.risk_manager: Optional[RiskManager] = None
        self.trade_executor: Optional[TradeExecutor] = None
        self.position_tracker: Optional[PositionTracker] = None
        self.connection_recovery: Optional[ConnectionRecovery] = None
        self.data_validator: Optional[DataValidator] = None
        
        # Bot state
        self._state = BotState.STOPPED
        self._last_iteration_time: Optional[datetime] = None
        self._iteration_count = 0
        
        # Trading parameters from config
        self.symbol = self.config.trading.symbol
        self.interval = self.config.trading.timeframe
        self.loop_interval = self.config.performance.update_interval_seconds
        
        self.logger.info(f"TradingBot initialized for {self.symbol} on {self.interval} timeframe")
    
    def _build_raw_config(self) -> Dict[str, Any]:
        """Build a raw config dict from the TradingBotConfig object."""
        return {
            'api': {
                'api_key': self.config.api.key,
                'api_secret': self.config.api.secret,
                'testnet': self.config.api.testnet
            },
            'trading': {
                'symbol': self.config.trading.symbol,
                'interval': self.config.trading.timeframe,
                'loop_interval': self.config.performance.update_interval_seconds
            },
            'strategy': {
                'short_ma_period': self.config.strategy.short_ma_period,
                'long_ma_period': self.config.strategy.long_ma_period
            },
            'risk': {
                'max_position_size': self.config.risk.max_position_size,
                'max_daily_loss': self.config.risk.daily_loss_limit / 100,
                'stop_loss_percent': self.config.risk.stop_loss_percent / 100
            },
            'persistence': {
                'file': 'positions.json'
            }
        }
    
    @property
    def state(self) -> BotState:
        """Get current bot state."""
        return self._state
    
    def _initialize_components(self) -> bool:
        """
        Initialize all trading components.
        
        Returns:
            True if initialization successful
        """
        try:
            self.logger.info("Initializing trading components...")
            
            # API Client
            self.api_client = BinanceClient(
                api_key=self.config.api.key,
                api_secret=self.config.api.secret,
                testnet=self.config.api.testnet
            )
            
            # Connect to API
            if not self.api_client.connect():
                raise BinanceClientError("Failed to connect to Binance API")
            
            # Market Data Collector
            self.market_data_collector = MarketDataCollector(
                api_client=self.api_client,
                symbol=self.symbol
            )
            
            # Initialize the buffer with historical data
            self.market_data_collector.initialize_buffer(interval=self.interval)
            
            # Strategy Engine
            self.strategy = MovingAverageStrategy(
                short_period=self.config.strategy.short_ma_period,
                long_period=self.config.strategy.long_ma_period
            )
            
            # Risk Manager
            self.risk_manager = RiskManager(
                max_position_size=self.config.risk.max_position_size,
                daily_loss_limit=self.config.risk.daily_loss_limit,
                stop_loss_percent=self.config.risk.stop_loss_percent,
                position_size_percent=self.config.risk.position_size_percent
            )
            
            # Trade Executor
            self.trade_executor = TradeExecutor(
                api_client=self.api_client,
                risk_manager=self.risk_manager
            )
            
            # Position Tracker
            self.position_tracker = PositionTracker(
                persistence_file='positions.json'
            )
            
            # Connection Recovery
            self.connection_recovery = ConnectionRecovery(
                error_handler=self.error_handler,
                max_reconnect_attempts=10
            )
            
            # Data Validator
            self.data_validator = DataValidator(self.error_handler)
            
            self.logger.info("All components initialized successfully")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to initialize components: {e}")
            self.error_handler.record_error(
                e,
                category=ErrorCategory.SYSTEM,
                severity=ErrorSeverity.CRITICAL
            )
            return False
    
    def start(self) -> bool:
        """
        Start the trading bot.
        
        Returns:
            True if started successfully
        """
        if self._state != BotState.STOPPED:
            self.logger.warning(f"Cannot start bot in state: {self._state}")
            return False
        
        self._state = BotState.STARTING
        self.logger.info("Starting TradingBot...")
        
        try:
            # Initialize components
            if not self._initialize_components():
                self._state = BotState.ERROR
                return False
            
            # Load any persisted positions
            self._load_persisted_state()
            
            self._state = BotState.RUNNING
            self.logger.info("TradingBot started successfully")
            
            self.activity_logger.log_metric('bot_started', datetime.now().isoformat())
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to start bot: {e}")
            self.error_handler.record_error(e, severity=ErrorSeverity.CRITICAL)
            self._state = BotState.ERROR
            return False
    
    def stop(self) -> None:
        """Stop the trading bot gracefully."""
        if self._state == BotState.STOPPED:
            return
        
        self._state = BotState.STOPPING
        self.logger.info("Stopping TradingBot...")
        
        self._graceful_shutdown()
        
        self._state = BotState.STOPPED
        self.logger.info("TradingBot stopped")
    
    def _graceful_shutdown(self) -> None:
        """Perform graceful shutdown procedures."""
        self.logger.info("Performing graceful shutdown...")
        
        try:
            # Save current state
            self._save_state()
            
            # Log final metrics
            if self.activity_logger:
                self.activity_logger.log_metrics_summary()
            
            # Disconnect from API
            if self.api_client:
                self.api_client.disconnect()
            
            self.logger.info("Graceful shutdown complete")
            
        except Exception as e:
            self.logger.error(f"Error during shutdown: {e}")
    
    def _load_persisted_state(self) -> None:
        """Load persisted state from previous session."""
        try:
            if self.position_tracker:
                self.position_tracker.load_state()
                
                # Restore position to trade executor if exists
                positions = self.position_tracker.get_open_positions()
                if positions:
                    self.logger.info(f"Restored {len(positions)} open positions")
                    for pos in positions:
                        self.trade_executor.set_position(pos)
                        
        except Exception as e:
            self.logger.warning(f"Could not load persisted state: {e}")
    
    def _save_state(self) -> None:
        """Save current state for recovery."""
        try:
            if self.position_tracker:
                self.position_tracker.save_state()
                self.logger.info("State saved successfully")
        except Exception as e:
            self.logger.error(f"Failed to save state: {e}")
    
    def run_iteration(self) -> bool:
        """
        Run a single trading iteration.
        
        Returns:
            True if iteration completed successfully
        """
        if self._state != BotState.RUNNING:
            return False
        
        self._iteration_count += 1
        self._last_iteration_time = datetime.now()
        
        try:
            # Check if shutdown requested
            if self.error_handler.should_shutdown():
                self.logger.warning("Shutdown requested, stopping iteration")
                return False
            
            # Step 1: Collect market data
            market_data = self._collect_market_data()
            if market_data is None:
                return False
            
            # Step 2: Generate trading signal
            signal = self._generate_signal(market_data)
            if signal is None:
                return True  # No signal is OK
            
            # Step 3: Execute signal if actionable
            if signal.signal_type.value != 'HOLD':
                self._execute_signal(signal)
            
            # Step 4: Check stop loss
            self._check_stop_loss(market_data)
            
            # Step 5: Update metrics
            self._update_metrics()
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error in trading iteration: {e}")
            self.error_handler.record_error(e)
            return False
    
    def _collect_market_data(self) -> Optional[List]:
        """Collect and validate market data."""
        try:
            # Check connection health
            if self.connection_recovery.should_check_health():
                if not self.connection_recovery.perform_health_check(
                    lambda: self.api_client.is_connected()
                ):
                    # Attempt reconnection
                    self.logger.warning("Connection unhealthy, attempting reconnect...")
                    if not self.connection_recovery.attempt_reconnect(
                        self.api_client.connect,
                        self.api_client.disconnect
                    ):
                        return None
            
            # Update market data buffer (may return 0 if no new candles)
            try:
                self.market_data_collector.update_buffer(interval=self.interval)
            except Exception as e:
                # If update fails but we have existing data, continue with that
                if self.market_data_collector.get_buffer_size() > 0:
                    self.logger.debug(f"Buffer update skipped: {e}")
                else:
                    raise
            
            data = self.market_data_collector.get_buffer_data()
            
            if not data or len(data) == 0:
                self.logger.warning("No market data available")
                return None
            
            # Validate latest data point
            latest = data[-1]
            is_valid, error = self.data_validator.validate_market_data({
                'open': latest.open_price,
                'high': latest.high_price,
                'low': latest.low_price,
                'close': latest.close_price,
                'volume': latest.volume
            })
            
            if not is_valid:
                self.logger.warning(f"Invalid market data: {error}")
                return None
            
            return data
            
        except Exception as e:
            self.logger.error(f"Failed to collect market data: {e}")
            self.error_handler.record_error(e, category=ErrorCategory.API)
            return None
    
    def _generate_signal(self, market_data: List) -> Optional[Any]:
        """Generate trading signal from market data."""
        try:
            # Use strategy's process_klines method
            signal = self.strategy.process_klines(market_data)
            
            if signal:
                self.activity_logger.log_signal(
                    signal_type=signal.signal_type.value,
                    symbol=self.symbol,
                    price=signal.price,
                    confidence=signal.confidence
                )
            
            return signal
            
        except Exception as e:
            self.logger.error(f"Failed to generate signal: {e}")
            self.error_handler.record_error(e, category=ErrorCategory.EXECUTION)
            return None
    
    def _execute_signal(self, signal) -> None:
        """Execute a trading signal."""
        try:
            # Check risk limits
            is_halted, reason = self.risk_manager.is_trading_halted()
            if is_halted:
                self.logger.warning(f"Trading halted: {reason}")
                return
            
            # Execute the signal
            result = self.trade_executor.execute_signal(signal, self.symbol)
            
            if result.success:
                self.logger.info(f"Signal executed: {result.message}")
                
                # Log the order
                if result.order:
                    self.activity_logger.log_order(
                        order_id=result.order.order_id,
                        symbol=self.symbol,
                        side=result.order.side,
                        quantity=result.executed_quantity,
                        price=result.executed_price,
                        status='FILLED'
                    )
                
                # Update position tracker
                position = self.trade_executor.get_current_position()
                if position:
                    self.position_tracker.update_position(position)
            else:
                self.logger.warning(f"Signal execution failed: {result.message}")
                
        except Exception as e:
            self.logger.error(f"Failed to execute signal: {e}")
            self.error_handler.record_error(e, category=ErrorCategory.EXECUTION)
    
    def _check_stop_loss(self, market_data: List) -> None:
        """Check and execute stop loss if triggered."""
        try:
            if not self.trade_executor.has_open_position():
                return
            
            current_price = market_data[-1].close_price
            result = self.trade_executor.check_stop_loss(current_price)
            
            if result and result.success:
                self.logger.warning(f"Stop loss triggered: {result.message}")
                
                # Log the trade
                position = self.trade_executor.get_current_position()
                if position:
                    self.activity_logger.log_trade(
                        symbol=self.symbol,
                        side=position.side,
                        entry_price=position.entry_price,
                        exit_price=current_price,
                        quantity=position.quantity,
                        pnl=position.unrealized_pnl or 0
                    )
                    
        except Exception as e:
            self.logger.error(f"Error checking stop loss: {e}")
    
    def _update_metrics(self) -> None:
        """Update and log performance metrics."""
        try:
            # Log periodic metrics summary
            if self._iteration_count % 60 == 0:  # Every 60 iterations
                self.activity_logger.log_metrics_summary()
                
                # Log error stats
                error_stats = self.error_handler.get_error_stats()
                self.activity_logger.log_metric('error_stats', error_stats)
                
        except Exception as e:
            self.logger.warning(f"Failed to update metrics: {e}")
    
    def run(self) -> None:
        """
        Run the main trading loop.
        
        This method blocks until the bot is stopped.
        """
        if not self.start():
            self.logger.error("Failed to start bot")
            return
        
        self.logger.info(f"Starting main trading loop (interval: {self.loop_interval}s)")
        
        try:
            while self._state == BotState.RUNNING:
                # Check for shutdown
                if self.error_handler.should_shutdown():
                    self.logger.warning("Shutdown requested")
                    break
                
                # Run iteration
                iteration_start = time.time()
                self.run_iteration()
                iteration_duration = time.time() - iteration_start
                
                # Sleep until next iteration
                sleep_time = max(0, self.loop_interval - iteration_duration)
                if sleep_time > 0:
                    time.sleep(sleep_time)
                    
        except KeyboardInterrupt:
            self.logger.info("Keyboard interrupt received")
        except Exception as e:
            self.logger.error(f"Unexpected error in main loop: {e}")
            self.error_handler.record_error(e, severity=ErrorSeverity.CRITICAL)
        finally:
            self.stop()
    
    def pause(self) -> None:
        """Pause trading (keeps connection alive)."""
        if self._state == BotState.RUNNING:
            self._state = BotState.PAUSED
            self.logger.info("Trading paused")
    
    def resume(self) -> None:
        """Resume trading from paused state."""
        if self._state == BotState.PAUSED:
            self._state = BotState.RUNNING
            self.logger.info("Trading resumed")
    
    def get_status(self) -> Dict[str, Any]:
        """
        Get current bot status.
        
        Returns:
            Dictionary with status information
        """
        status = {
            'state': self._state.value,
            'symbol': self.symbol,
            'interval': self.interval,
            'iteration_count': self._iteration_count,
            'last_iteration': self._last_iteration_time.isoformat() if self._last_iteration_time else None,
        }
        
        # Add component status if available
        if self.api_client:
            status['api_connected'] = self.api_client.is_connected()
        
        if self.trade_executor:
            status['has_open_position'] = self.trade_executor.has_open_position()
            status['execution_stats'] = self.trade_executor.get_execution_stats()
        
        if self.risk_manager:
            is_halted, reason = self.risk_manager.is_trading_halted()
            status['trading_halted'] = is_halted
            status['halt_reason'] = reason if is_halted else None
        
        if self.error_handler:
            status['error_stats'] = self.error_handler.get_error_stats()
        
        return status
