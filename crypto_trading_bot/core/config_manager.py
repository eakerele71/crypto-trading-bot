"""
Configuration management for the crypto trading bot.

This module handles loading, validation, and management of configuration
parameters from YAML and JSON files.
"""

import json
import yaml
from pathlib import Path
from typing import Dict, Any, List, Optional, Union
from dataclasses import dataclass, field
from datetime import datetime

from crypto_trading_bot.utils.logger import get_logger


@dataclass
class APIConfig:
    """Binance API configuration."""
    key: str
    secret: str
    testnet: bool = True


@dataclass
class TradingConfig:
    """Trading configuration parameters."""
    symbol: str
    timeframe: str = "1h"


@dataclass
class StrategyConfig:
    """Moving average strategy configuration."""
    short_ma_period: int = 20
    long_ma_period: int = 50
    buffer_size: int = 200


@dataclass
class RiskConfig:
    """Risk management configuration."""
    position_size_percent: float = 2.0
    stop_loss_percent: float = 2.0
    daily_loss_limit: float = 5.0
    max_position_size: float = 1000.0


@dataclass
class LoggingConfig:
    """Logging configuration."""
    level: str = "INFO"
    max_file_size_mb: int = 10
    backup_count: int = 5


@dataclass
class ErrorHandlingConfig:
    """Error handling configuration."""
    max_retries: int = 3
    retry_delay_seconds: int = 1
    max_retry_delay_seconds: int = 60


@dataclass
class PerformanceConfig:
    """Performance and timing configuration."""
    update_interval_seconds: int = 60
    data_refresh_minutes: int = 5


@dataclass
class TradingBotConfig:
    """Complete trading bot configuration."""
    api: APIConfig
    trading: TradingConfig
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    error_handling: ErrorHandlingConfig = field(default_factory=ErrorHandlingConfig)
    performance: PerformanceConfig = field(default_factory=PerformanceConfig)
    
    # Metadata
    loaded_at: Optional[datetime] = None
    config_file: Optional[str] = None


class ConfigManager:
    """
    Configuration manager for the crypto trading bot.
    
    Handles loading, validation, and management of configuration parameters
    from YAML and JSON files with support for hot-reloading.
    """
    
    # Default configuration values
    DEFAULT_CONFIG = {
        'api': {
            'testnet': True
        },
        'trading': {
            'timeframe': '1h'
        },
        'strategy': {
            'short_ma_period': 20,
            'long_ma_period': 50,
            'buffer_size': 200
        },
        'risk': {
            'position_size_percent': 2.0,
            'stop_loss_percent': 2.0,
            'daily_loss_limit': 5.0,
            'max_position_size': 1000.0
        },
        'logging': {
            'level': 'INFO',
            'max_file_size_mb': 10,
            'backup_count': 5
        },
        'error_handling': {
            'max_retries': 3,
            'retry_delay_seconds': 1,
            'max_retry_delay_seconds': 60
        },
        'performance': {
            'update_interval_seconds': 60,
            'data_refresh_minutes': 5
        }
    }
    
    def __init__(self, config_file: str):
        """
        Initialize the configuration manager.
        
        Args:
            config_file: Path to the configuration file
        """
        self.config_file = Path(config_file)
        self.logger = get_logger(__name__)
        self._config: Optional[TradingBotConfig] = None
        self._last_modified: Optional[float] = None
        self._config_change_callbacks = []
        
    def load_config(self) -> TradingBotConfig:
        """
        Load configuration from file.
        
        Returns:
            Loaded and validated configuration
            
        Raises:
            FileNotFoundError: If configuration file doesn't exist
            ValueError: If configuration is invalid
        """
        if not self.config_file.exists():
            raise FileNotFoundError(f"Configuration file not found: {self.config_file}")
        
        try:
            # Check if file has been modified
            current_modified = self.config_file.stat().st_mtime
            if self._last_modified is None or current_modified > self._last_modified:
                self.logger.info(f"Loading configuration from {self.config_file}")
                
                # Load configuration data
                config_data = self._load_file_data()
                
                # Create configuration object
                self._config = self._create_config_object(config_data)
                self._config.loaded_at = datetime.now()
                self._config.config_file = str(self.config_file)
                
                # Validate configuration
                self.validate_config(config_data)
                
                self._last_modified = current_modified
                self.logger.info("Configuration loaded successfully")
                
                # Log configuration changes
                self._log_config_changes()
            
            return self._config
            
        except Exception as e:
            self.logger.error(f"Failed to load configuration: {e}")
            raise ValueError(f"Invalid configuration: {e}")
    
    def _load_file_data(self) -> Dict[str, Any]:
        """Load raw data from configuration file."""
        file_extension = self.config_file.suffix.lower()
        
        with open(self.config_file, 'r', encoding='utf-8') as f:
            if file_extension in ['.yaml', '.yml']:
                return yaml.safe_load(f) or {}
            elif file_extension == '.json':
                return json.load(f)
            else:
                # Try to detect format by content
                content = f.read()
                f.seek(0)
                
                try:
                    return yaml.safe_load(content) or {}
                except yaml.YAMLError:
                    try:
                        return json.loads(content)
                    except json.JSONDecodeError:
                        raise ValueError(f"Unsupported configuration file format: {file_extension}")
    
    def _create_config_object(self, config_data: Dict[str, Any]) -> TradingBotConfig:
        """Create configuration object from loaded data with defaults applied."""
        # Apply defaults to missing values
        config_with_defaults = self._apply_defaults(config_data)
        
        # Extract API configuration (required)
        api_data = config_with_defaults.get('api', {})
        if not api_data.get('key') or not api_data.get('secret'):
            raise ValueError("API key and secret are required")
        
        api_config = APIConfig(
            key=api_data['key'],
            secret=api_data['secret'],
            testnet=api_data.get('testnet', self.DEFAULT_CONFIG['api']['testnet'])
        )
        
        # Extract trading configuration (required)
        trading_data = config_with_defaults.get('trading', {})
        if not trading_data.get('symbol'):
            raise ValueError("Trading symbol is required")
        
        trading_config = TradingConfig(
            symbol=trading_data['symbol'],
            timeframe=trading_data.get('timeframe', self.DEFAULT_CONFIG['trading']['timeframe'])
        )
        
        # Extract optional configurations with defaults
        strategy_data = config_with_defaults.get('strategy', {})
        strategy_config = StrategyConfig(
            short_ma_period=strategy_data.get('short_ma_period', self.DEFAULT_CONFIG['strategy']['short_ma_period']),
            long_ma_period=strategy_data.get('long_ma_period', self.DEFAULT_CONFIG['strategy']['long_ma_period']),
            buffer_size=strategy_data.get('buffer_size', self.DEFAULT_CONFIG['strategy']['buffer_size'])
        )
        
        risk_data = config_with_defaults.get('risk', {})
        risk_config = RiskConfig(
            position_size_percent=risk_data.get('position_size_percent', self.DEFAULT_CONFIG['risk']['position_size_percent']),
            stop_loss_percent=risk_data.get('stop_loss_percent', self.DEFAULT_CONFIG['risk']['stop_loss_percent']),
            daily_loss_limit=risk_data.get('daily_loss_limit', self.DEFAULT_CONFIG['risk']['daily_loss_limit']),
            max_position_size=risk_data.get('max_position_size', self.DEFAULT_CONFIG['risk']['max_position_size'])
        )
        
        logging_data = config_with_defaults.get('logging', {})
        logging_config = LoggingConfig(
            level=logging_data.get('level', self.DEFAULT_CONFIG['logging']['level']),
            max_file_size_mb=logging_data.get('max_file_size_mb', self.DEFAULT_CONFIG['logging']['max_file_size_mb']),
            backup_count=logging_data.get('backup_count', self.DEFAULT_CONFIG['logging']['backup_count'])
        )
        
        error_handling_data = config_with_defaults.get('error_handling', {})
        error_handling_config = ErrorHandlingConfig(
            max_retries=error_handling_data.get('max_retries', self.DEFAULT_CONFIG['error_handling']['max_retries']),
            retry_delay_seconds=error_handling_data.get('retry_delay_seconds', self.DEFAULT_CONFIG['error_handling']['retry_delay_seconds']),
            max_retry_delay_seconds=error_handling_data.get('max_retry_delay_seconds', self.DEFAULT_CONFIG['error_handling']['max_retry_delay_seconds'])
        )
        
        performance_data = config_with_defaults.get('performance', {})
        performance_config = PerformanceConfig(
            update_interval_seconds=performance_data.get('update_interval_seconds', self.DEFAULT_CONFIG['performance']['update_interval_seconds']),
            data_refresh_minutes=performance_data.get('data_refresh_minutes', self.DEFAULT_CONFIG['performance']['data_refresh_minutes'])
        )
        
        return TradingBotConfig(
            api=api_config,
            trading=trading_config,
            strategy=strategy_config,
            risk=risk_config,
            logging=logging_config,
            error_handling=error_handling_config,
            performance=performance_config
        )
    
    def _apply_defaults(self, config_data: Dict[str, Any]) -> Dict[str, Any]:
        """Apply default values to missing configuration parameters."""
        result = {}
        
        for section, defaults in self.DEFAULT_CONFIG.items():
            if section in config_data:
                # Merge user config with defaults
                result[section] = {**defaults, **config_data[section]}
            else:
                # Use defaults if section is missing
                result[section] = defaults.copy()
                self.logger.warning(f"Configuration section '{section}' not found, using defaults")
        
        # Add any additional sections from user config that aren't in defaults
        for section, values in config_data.items():
            if section not in self.DEFAULT_CONFIG:
                result[section] = values
        
        return result
    
    def validate_config(self, config_data: Dict[str, Any]) -> bool:
        """
        Validate configuration parameters and apply defaults for invalid values.
        
        Args:
            config_data: Raw configuration data
            
        Returns:
            True if configuration is valid
            
        Raises:
            ValueError: If configuration has critical errors that cannot be fixed with defaults
        """
        errors = []
        warnings = []
        
        # Validate API configuration (critical - cannot use defaults)
        api_data = config_data.get('api', {})
        if not isinstance(api_data.get('key'), str) or not api_data['key'].strip():
            errors.append("API key must be a non-empty string")
        if not isinstance(api_data.get('secret'), str) or not api_data['secret'].strip():
            errors.append("API secret must be a non-empty string")
        
        # Validate trading configuration (critical - symbol required)
        trading_data = config_data.get('trading', {})
        if not isinstance(trading_data.get('symbol'), str) or not trading_data['symbol'].strip():
            errors.append("Trading symbol must be a non-empty string")
        
        # Validate timeframe (can use default)
        valid_timeframes = ['1m', '3m', '5m', '15m', '30m', '1h', '2h', '4h', '6h', '8h', '12h', '1d', '3d', '1w', '1M']
        if trading_data.get('timeframe') and trading_data['timeframe'] not in valid_timeframes:
            warnings.append(f"Invalid timeframe '{trading_data['timeframe']}', using default '1h'")
            trading_data['timeframe'] = '1h'
        
        # Validate strategy configuration (can use defaults)
        strategy_data = config_data.get('strategy', {})
        short_ma = strategy_data.get('short_ma_period')
        long_ma = strategy_data.get('long_ma_period')
        
        if short_ma is not None and (not isinstance(short_ma, int) or short_ma <= 0):
            warnings.append(f"Invalid short MA period '{short_ma}', using default 20")
            strategy_data['short_ma_period'] = 20
        
        if long_ma is not None and (not isinstance(long_ma, int) or long_ma <= 0):
            warnings.append(f"Invalid long MA period '{long_ma}', using default 50")
            strategy_data['long_ma_period'] = 50
        
        # Ensure short MA < long MA
        final_short_ma = strategy_data.get('short_ma_period', 20)
        final_long_ma = strategy_data.get('long_ma_period', 50)
        if final_short_ma >= final_long_ma:
            warnings.append(f"Short MA period ({final_short_ma}) must be less than long MA period ({final_long_ma}), using defaults 20/50")
            strategy_data['short_ma_period'] = 20
            strategy_data['long_ma_period'] = 50
            final_long_ma = 50
        
        # Validate buffer size
        buffer_size = strategy_data.get('buffer_size')
        if buffer_size is not None and (not isinstance(buffer_size, int) or buffer_size < final_long_ma):
            warnings.append(f"Buffer size must be at least {final_long_ma} (long MA period), using default 200")
            strategy_data['buffer_size'] = max(200, final_long_ma)
        
        # Validate risk configuration (can use defaults)
        risk_data = config_data.get('risk', {})
        
        position_size = risk_data.get('position_size_percent')
        if position_size is not None and (not isinstance(position_size, (int, float)) or position_size <= 0 or position_size > 100):
            warnings.append(f"Invalid position size percent '{position_size}', using default 2.0")
            risk_data['position_size_percent'] = 2.0
        
        stop_loss = risk_data.get('stop_loss_percent')
        if stop_loss is not None and (not isinstance(stop_loss, (int, float)) or stop_loss <= 0 or stop_loss > 50):
            warnings.append(f"Invalid stop loss percent '{stop_loss}', using default 2.0")
            risk_data['stop_loss_percent'] = 2.0
        
        daily_loss = risk_data.get('daily_loss_limit')
        if daily_loss is not None and (not isinstance(daily_loss, (int, float)) or daily_loss <= 0 or daily_loss > 100):
            warnings.append(f"Invalid daily loss limit '{daily_loss}', using default 5.0")
            risk_data['daily_loss_limit'] = 5.0
        
        max_position = risk_data.get('max_position_size')
        if max_position is not None and (not isinstance(max_position, (int, float)) or max_position <= 0):
            warnings.append(f"Invalid max position size '{max_position}', using default 1000.0")
            risk_data['max_position_size'] = 1000.0
        
        # Validate logging configuration (can use defaults)
        logging_data = config_data.get('logging', {})
        valid_log_levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR']
        if logging_data.get('level') and logging_data['level'] not in valid_log_levels:
            warnings.append(f"Invalid log level '{logging_data['level']}', using default 'INFO'")
            logging_data['level'] = 'INFO'
        
        # Log warnings for invalid values that were corrected
        for warning in warnings:
            self.logger.warning(f"Configuration validation: {warning}")
        
        # Raise error for critical issues
        if errors:
            raise ValueError(f"Configuration validation failed: {'; '.join(errors)}")
        
        return True
    
    def get_trading_pairs(self) -> List[str]:
        """
        Get list of trading pairs from configuration.
        
        Returns:
            List of trading pair symbols
        """
        if not self._config:
            self.load_config()
        
        # Currently supports single trading pair, but designed for future expansion
        return [self._config.trading.symbol]
    
    def get_strategy_params(self) -> Dict[str, Any]:
        """
        Get strategy parameters from configuration.
        
        Returns:
            Dictionary of strategy parameters
        """
        if not self._config:
            self.load_config()
        
        return {
            'short_ma_period': self._config.strategy.short_ma_period,
            'long_ma_period': self._config.strategy.long_ma_period,
            'buffer_size': self._config.strategy.buffer_size
        }
    
    def get_risk_params(self) -> Dict[str, Any]:
        """
        Get risk management parameters from configuration.
        
        Returns:
            Dictionary of risk parameters
        """
        if not self._config:
            self.load_config()
        
        return {
            'position_size_percent': self._config.risk.position_size_percent,
            'stop_loss_percent': self._config.risk.stop_loss_percent,
            'daily_loss_limit': self._config.risk.daily_loss_limit,
            'max_position_size': self._config.risk.max_position_size
        }
    
    def get_config(self) -> TradingBotConfig:
        """
        Get the complete configuration object.
        
        Returns:
            Complete configuration object
        """
        if not self._config:
            self.load_config()
        return self._config
    
    def reload_config(self) -> TradingBotConfig:
        """
        Force reload configuration from file.
        
        Returns:
            Reloaded configuration
        """
        old_config = self._config
        self._last_modified = None
        new_config = self.load_config()
        
        # Notify callbacks of configuration change
        if old_config and self._config_has_changed(old_config, new_config):
            self._notify_config_change(old_config, new_config)
        
        return new_config
    
    def add_config_change_callback(self, callback):
        """
        Add a callback to be notified when configuration changes.
        
        Args:
            callback: Function to call when config changes (old_config, new_config)
        """
        self._config_change_callbacks.append(callback)
    
    def remove_config_change_callback(self, callback):
        """
        Remove a configuration change callback.
        
        Args:
            callback: Callback function to remove
        """
        if callback in self._config_change_callbacks:
            self._config_change_callbacks.remove(callback)
    
    def _config_has_changed(self, old_config: TradingBotConfig, new_config: TradingBotConfig) -> bool:
        """Check if configuration has meaningfully changed."""
        # Compare key configuration parameters
        return (
            old_config.trading.symbol != new_config.trading.symbol or
            old_config.trading.timeframe != new_config.trading.timeframe or
            old_config.strategy.short_ma_period != new_config.strategy.short_ma_period or
            old_config.strategy.long_ma_period != new_config.strategy.long_ma_period or
            old_config.risk.position_size_percent != new_config.risk.position_size_percent or
            old_config.risk.stop_loss_percent != new_config.risk.stop_loss_percent or
            old_config.risk.daily_loss_limit != new_config.risk.daily_loss_limit
        )
    
    def _notify_config_change(self, old_config: TradingBotConfig, new_config: TradingBotConfig):
        """Notify all callbacks of configuration change."""
        for callback in self._config_change_callbacks:
            try:
                callback(old_config, new_config)
            except Exception as e:
                self.logger.error(f"Error in config change callback: {e}")
    
    def check_for_config_changes(self) -> bool:
        """
        Check if configuration file has been modified and reload if necessary.
        
        Returns:
            True if configuration was reloaded, False otherwise
        """
        if not self.config_file.exists():
            return False
        
        current_modified = self.config_file.stat().st_mtime
        if self._last_modified is None or current_modified > self._last_modified:
            old_config = self._config
            self.load_config()
            
            if old_config and self._config_has_changed(old_config, self._config):
                self._notify_config_change(old_config, self._config)
                return True
        
        return False
    
    def _log_config_changes(self) -> None:
        """Log configuration changes for audit purposes."""
        if not self._config:
            return
        
        self.logger.info("Configuration loaded with the following parameters:")
        self.logger.info(f"  Trading Symbol: {self._config.trading.symbol}")
        self.logger.info(f"  Timeframe: {self._config.trading.timeframe}")
        self.logger.info(f"  Short MA Period: {self._config.strategy.short_ma_period}")
        self.logger.info(f"  Long MA Period: {self._config.strategy.long_ma_period}")
        self.logger.info(f"  Position Size: {self._config.risk.position_size_percent}%")
        self.logger.info(f"  Stop Loss: {self._config.risk.stop_loss_percent}%")
        self.logger.info(f"  Daily Loss Limit: {self._config.risk.daily_loss_limit}%")
        self.logger.info(f"  Testnet Mode: {self._config.api.testnet}")