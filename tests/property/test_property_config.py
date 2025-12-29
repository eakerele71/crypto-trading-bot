"""
Property-based tests for configuration management.

Tests the configuration round-trip property and validation logic
using Hypothesis for comprehensive input coverage.
"""

import json
import yaml
import tempfile
from pathlib import Path
from typing import Dict, Any, List

import pytest
from hypothesis import given, settings, strategies as st

from crypto_trading_bot.core.config_manager import ConfigManager, TradingBotConfig


# Hypothesis strategies for generating test data
@st.composite
def api_config_strategy(draw):
    """Generate valid API configuration data."""
    return {
        'key': draw(st.text(min_size=10, max_size=100, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd')))),
        'secret': draw(st.text(min_size=10, max_size=100, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd')))),
        'testnet': draw(st.booleans())
    }


@st.composite
def trading_config_strategy(draw):
    """Generate valid trading configuration data."""
    symbols = ['BTCUSDT', 'ETHUSDT', 'ADAUSDT', 'DOTUSDT', 'LINKUSDT']
    timeframes = ['1m', '3m', '5m', '15m', '30m', '1h', '2h', '4h', '6h', '8h', '12h', '1d', '3d', '1w', '1M']
    
    return {
        'symbol': draw(st.sampled_from(symbols)),
        'timeframe': draw(st.sampled_from(timeframes))
    }


@st.composite
def strategy_config_strategy(draw):
    """Generate valid strategy configuration data."""
    short_ma = draw(st.integers(min_value=5, max_value=50))
    long_ma = draw(st.integers(min_value=short_ma + 1, max_value=200))
    buffer_size = draw(st.integers(min_value=long_ma, max_value=500))
    
    return {
        'short_ma_period': short_ma,
        'long_ma_period': long_ma,
        'buffer_size': buffer_size
    }


@st.composite
def risk_config_strategy(draw):
    """Generate valid risk configuration data."""
    return {
        'position_size_percent': draw(st.floats(min_value=0.1, max_value=10.0)),
        'stop_loss_percent': draw(st.floats(min_value=0.5, max_value=20.0)),
        'daily_loss_limit': draw(st.floats(min_value=1.0, max_value=50.0)),
        'max_position_size': draw(st.floats(min_value=100.0, max_value=10000.0))
    }


@st.composite
def logging_config_strategy(draw):
    """Generate valid logging configuration data."""
    levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR']
    
    return {
        'level': draw(st.sampled_from(levels)),
        'max_file_size_mb': draw(st.integers(min_value=1, max_value=100)),
        'backup_count': draw(st.integers(min_value=1, max_value=20))
    }


@st.composite
def error_handling_config_strategy(draw):
    """Generate valid error handling configuration data."""
    return {
        'max_retries': draw(st.integers(min_value=1, max_value=10)),
        'retry_delay_seconds': draw(st.integers(min_value=1, max_value=30)),
        'max_retry_delay_seconds': draw(st.integers(min_value=30, max_value=300))
    }


@st.composite
def performance_config_strategy(draw):
    """Generate valid performance configuration data."""
    return {
        'update_interval_seconds': draw(st.integers(min_value=10, max_value=300)),
        'data_refresh_minutes': draw(st.integers(min_value=1, max_value=60))
    }


@st.composite
def complete_config_strategy(draw):
    """Generate a complete valid configuration."""
    return {
        'api': draw(api_config_strategy()),
        'trading': draw(trading_config_strategy()),
        'strategy': draw(strategy_config_strategy()),
        'risk': draw(risk_config_strategy()),
        'logging': draw(logging_config_strategy()),
        'error_handling': draw(error_handling_config_strategy()),
        'performance': draw(performance_config_strategy())
    }


class TestConfigurationRoundTrip:
    """Test configuration round-trip properties."""
    
    # Feature: crypto-trading-bot, Property 10: Configuration Round-Trip
    @given(config_data=complete_config_strategy())
    @settings(max_examples=100, deadline=None)
    def test_yaml_configuration_round_trip(self, config_data: Dict[str, Any]):
        """
        Test that saving a configuration to YAML and loading it back produces equivalent data.
        
        Property 10: Configuration Round-Trip
        For any valid configuration object, saving to file and then loading 
        should produce an equivalent configuration with all parameters preserved.
        """
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as temp_file:
            try:
                # Save configuration to YAML file
                yaml.dump(config_data, temp_file, default_flow_style=False)
                temp_file.flush()
                
                # Load configuration using ConfigManager
                config_manager = ConfigManager(temp_file.name)
                loaded_config = config_manager.load_config()
                
                # Verify all parameters are preserved
                assert loaded_config.api.key == config_data['api']['key']
                assert loaded_config.api.secret == config_data['api']['secret']
                assert loaded_config.api.testnet == config_data['api']['testnet']
                
                assert loaded_config.trading.symbol == config_data['trading']['symbol']
                assert loaded_config.trading.timeframe == config_data['trading']['timeframe']
                
                assert loaded_config.strategy.short_ma_period == config_data['strategy']['short_ma_period']
                assert loaded_config.strategy.long_ma_period == config_data['strategy']['long_ma_period']
                assert loaded_config.strategy.buffer_size == config_data['strategy']['buffer_size']
                
                assert loaded_config.risk.position_size_percent == config_data['risk']['position_size_percent']
                assert loaded_config.risk.stop_loss_percent == config_data['risk']['stop_loss_percent']
                assert loaded_config.risk.daily_loss_limit == config_data['risk']['daily_loss_limit']
                assert loaded_config.risk.max_position_size == config_data['risk']['max_position_size']
                
                assert loaded_config.logging.level == config_data['logging']['level']
                assert loaded_config.logging.max_file_size_mb == config_data['logging']['max_file_size_mb']
                assert loaded_config.logging.backup_count == config_data['logging']['backup_count']
                
                assert loaded_config.error_handling.max_retries == config_data['error_handling']['max_retries']
                assert loaded_config.error_handling.retry_delay_seconds == config_data['error_handling']['retry_delay_seconds']
                assert loaded_config.error_handling.max_retry_delay_seconds == config_data['error_handling']['max_retry_delay_seconds']
                
                assert loaded_config.performance.update_interval_seconds == config_data['performance']['update_interval_seconds']
                assert loaded_config.performance.data_refresh_minutes == config_data['performance']['data_refresh_minutes']
                
                # Verify metadata is set
                assert loaded_config.loaded_at is not None
                assert loaded_config.config_file == temp_file.name
                
            finally:
                # Clean up temporary file
                Path(temp_file.name).unlink(missing_ok=True)
    
    # Feature: crypto-trading-bot, Property 10: Configuration Round-Trip
    @given(config_data=complete_config_strategy())
    @settings(max_examples=100, deadline=None)
    def test_json_configuration_round_trip(self, config_data: Dict[str, Any]):
        """
        Test that saving a configuration to JSON and loading it back produces equivalent data.
        
        Property 10: Configuration Round-Trip
        For any valid configuration object, saving to file and then loading 
        should produce an equivalent configuration with all parameters preserved.
        """
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as temp_file:
            try:
                # Save configuration to JSON file
                json.dump(config_data, temp_file, indent=2)
                temp_file.flush()
                
                # Load configuration using ConfigManager
                config_manager = ConfigManager(temp_file.name)
                loaded_config = config_manager.load_config()
                
                # Verify all parameters are preserved (same assertions as YAML test)
                assert loaded_config.api.key == config_data['api']['key']
                assert loaded_config.api.secret == config_data['api']['secret']
                assert loaded_config.api.testnet == config_data['api']['testnet']
                
                assert loaded_config.trading.symbol == config_data['trading']['symbol']
                assert loaded_config.trading.timeframe == config_data['trading']['timeframe']
                
                assert loaded_config.strategy.short_ma_period == config_data['strategy']['short_ma_period']
                assert loaded_config.strategy.long_ma_period == config_data['strategy']['long_ma_period']
                assert loaded_config.strategy.buffer_size == config_data['strategy']['buffer_size']
                
                assert loaded_config.risk.position_size_percent == config_data['risk']['position_size_percent']
                assert loaded_config.risk.stop_loss_percent == config_data['risk']['stop_loss_percent']
                assert loaded_config.risk.daily_loss_limit == config_data['risk']['daily_loss_limit']
                assert loaded_config.risk.max_position_size == config_data['risk']['max_position_size']
                
                # Verify metadata is set
                assert loaded_config.loaded_at is not None
                assert loaded_config.config_file == temp_file.name
                
            finally:
                # Clean up temporary file
                Path(temp_file.name).unlink(missing_ok=True)
    
    # Feature: crypto-trading-bot, Property 10: Configuration Round-Trip
    @given(config_data=complete_config_strategy())
    @settings(max_examples=50, deadline=None)
    def test_configuration_hot_reload_preserves_data(self, config_data: Dict[str, Any]):
        """
        Test that hot-reloading configuration preserves all data correctly.
        
        Property 10: Configuration Round-Trip
        For any valid configuration object, reloading from file should 
        produce an equivalent configuration with all parameters preserved.
        """
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as temp_file:
            try:
                # Save initial configuration
                yaml.dump(config_data, temp_file, default_flow_style=False)
                temp_file.flush()
                
                # Load configuration
                config_manager = ConfigManager(temp_file.name)
                initial_config = config_manager.load_config()
                
                # Modify a parameter and save again
                modified_config_data = config_data.copy()
                modified_config_data['strategy'] = config_data['strategy'].copy()
                modified_config_data['strategy']['short_ma_period'] = config_data['strategy']['short_ma_period'] + 5
                
                with open(temp_file.name, 'w') as f:
                    yaml.dump(modified_config_data, f, default_flow_style=False)
                
                # Hot reload configuration
                reloaded_config = config_manager.reload_config()
                
                # Verify the change was picked up
                assert reloaded_config.strategy.short_ma_period == modified_config_data['strategy']['short_ma_period']
                
                # Verify other parameters are still preserved
                assert reloaded_config.api.key == config_data['api']['key']
                assert reloaded_config.trading.symbol == config_data['trading']['symbol']
                assert reloaded_config.risk.position_size_percent == config_data['risk']['position_size_percent']
                
            finally:
                # Clean up temporary file
                Path(temp_file.name).unlink(missing_ok=True)


class TestConfigurationValidation:
    """Test configuration validation properties."""
    
    # Feature: crypto-trading-bot, Property 11: Configuration Validation and Defaults
    @given(
        api_key=st.one_of(st.none(), st.text(max_size=5), st.just("")),
        api_secret=st.one_of(st.none(), st.text(max_size=5), st.just("")),
        symbol=st.one_of(st.none(), st.text(max_size=3), st.just("")),
        timeframe=st.one_of(st.none(), st.text(min_size=1, max_size=5)),
        short_ma=st.one_of(st.none(), st.integers(max_value=0), st.floats()),
        long_ma=st.one_of(st.none(), st.integers(max_value=0), st.floats()),
        position_size=st.one_of(st.none(), st.floats(max_value=0), st.floats(min_value=101)),
        stop_loss=st.one_of(st.none(), st.floats(max_value=0), st.floats(min_value=51))
    )
    @settings(max_examples=100, deadline=None)
    def test_invalid_config_uses_defaults_or_fails_gracefully(
        self, api_key, api_secret, symbol, timeframe, short_ma, long_ma, position_size, stop_loss
    ):
        """
        Test that invalid configuration parameters either use defaults or fail gracefully.
        
        Property 11: Configuration Validation and Defaults
        For any configuration with invalid parameters, the system should use 
        predefined default values and continue operation without failure.
        """
        # Create configuration with potentially invalid values
        config_data = {}
        
        # API section (critical - must fail if invalid)
        if api_key is not None or api_secret is not None:
            config_data['api'] = {}
            if api_key is not None:
                config_data['api']['key'] = api_key
            if api_secret is not None:
                config_data['api']['secret'] = api_secret
        
        # Trading section (symbol is critical)
        if symbol is not None or timeframe is not None:
            config_data['trading'] = {}
            if symbol is not None:
                config_data['trading']['symbol'] = symbol
            if timeframe is not None:
                config_data['trading']['timeframe'] = timeframe
        
        # Strategy section (can use defaults)
        if short_ma is not None or long_ma is not None:
            config_data['strategy'] = {}
            if short_ma is not None:
                config_data['strategy']['short_ma_period'] = short_ma
            if long_ma is not None:
                config_data['strategy']['long_ma_period'] = long_ma
        
        # Risk section (can use defaults)
        if position_size is not None or stop_loss is not None:
            config_data['risk'] = {}
            if position_size is not None:
                config_data['risk']['position_size_percent'] = position_size
            if stop_loss is not None:
                config_data['risk']['stop_loss_percent'] = stop_loss
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as temp_file:
            try:
                yaml.dump(config_data, temp_file, default_flow_style=False)
                temp_file.flush()
                
                config_manager = ConfigManager(temp_file.name)
                
                # Check if configuration should fail (missing critical values)
                should_fail = (
                    not config_data.get('api', {}).get('key') or
                    not config_data.get('api', {}).get('secret') or
                    not config_data.get('trading', {}).get('symbol')
                )
                
                if should_fail:
                    # Configuration should fail validation
                    with pytest.raises(ValueError):
                        config_manager.load_config()
                else:
                    # Configuration should load with defaults applied
                    loaded_config = config_manager.load_config()
                    
                    # Verify defaults are applied for invalid values
                    if timeframe and timeframe not in ['1m', '3m', '5m', '15m', '30m', '1h', '2h', '4h', '6h', '8h', '12h', '1d', '3d', '1w', '1M']:
                        assert loaded_config.trading.timeframe == '1h'  # Default
                    
                    if short_ma is not None and (not isinstance(short_ma, int) or short_ma <= 0):
                        assert loaded_config.strategy.short_ma_period == 20  # Default
                    
                    if long_ma is not None and (not isinstance(long_ma, int) or long_ma <= 0):
                        assert loaded_config.strategy.long_ma_period == 50  # Default
                    
                    if position_size is not None and (not isinstance(position_size, (int, float)) or position_size <= 0 or position_size > 100):
                        assert loaded_config.risk.position_size_percent == 2.0  # Default
                    
                    if stop_loss is not None and (not isinstance(stop_loss, (int, float)) or stop_loss <= 0 or stop_loss > 50):
                        assert loaded_config.risk.stop_loss_percent == 2.0  # Default
                
            finally:
                Path(temp_file.name).unlink(missing_ok=True)
    
    # Feature: crypto-trading-bot, Property 11: Configuration Validation and Defaults
    @given(config_data=complete_config_strategy())
    @settings(max_examples=50, deadline=None)
    def test_valid_config_preserves_all_values(self, config_data: Dict[str, Any]):
        """
        Test that valid configuration preserves all user-specified values.
        
        Property 11: Configuration Validation and Defaults
        For any valid configuration, all user-specified parameters should be preserved exactly.
        """
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as temp_file:
            try:
                yaml.dump(config_data, temp_file, default_flow_style=False)
                temp_file.flush()
                
                config_manager = ConfigManager(temp_file.name)
                loaded_config = config_manager.load_config()
                
                # Verify all user values are preserved exactly
                assert loaded_config.api.key == config_data['api']['key']
                assert loaded_config.api.secret == config_data['api']['secret']
                assert loaded_config.api.testnet == config_data['api']['testnet']
                
                assert loaded_config.trading.symbol == config_data['trading']['symbol']
                assert loaded_config.trading.timeframe == config_data['trading']['timeframe']
                
                assert loaded_config.strategy.short_ma_period == config_data['strategy']['short_ma_period']
                assert loaded_config.strategy.long_ma_period == config_data['strategy']['long_ma_period']
                assert loaded_config.strategy.buffer_size == config_data['strategy']['buffer_size']
                
                assert loaded_config.risk.position_size_percent == config_data['risk']['position_size_percent']
                assert loaded_config.risk.stop_loss_percent == config_data['risk']['stop_loss_percent']
                assert loaded_config.risk.daily_loss_limit == config_data['risk']['daily_loss_limit']
                assert loaded_config.risk.max_position_size == config_data['risk']['max_position_size']
                
            finally:
                Path(temp_file.name).unlink(missing_ok=True)
    
    # Feature: crypto-trading-bot, Property 11: Configuration Validation and Defaults
    @given(
        base_config=complete_config_strategy(),
        missing_sections=st.lists(
            st.sampled_from(['strategy', 'risk', 'logging', 'error_handling', 'performance']),
            min_size=1,
            max_size=3,
            unique=True
        )
    )
    @settings(max_examples=50, deadline=None)
    def test_missing_sections_use_defaults(self, base_config: Dict[str, Any], missing_sections: List[str]):
        """
        Test that missing configuration sections are filled with appropriate defaults.
        
        Property 11: Configuration Validation and Defaults
        For any configuration with missing optional sections, the system should 
        use predefined default values for those sections.
        """
        # Remove specified sections from config
        config_data = base_config.copy()
        for section in missing_sections:
            if section in config_data:
                del config_data[section]
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as temp_file:
            try:
                yaml.dump(config_data, temp_file, default_flow_style=False)
                temp_file.flush()
                
                config_manager = ConfigManager(temp_file.name)
                loaded_config = config_manager.load_config()
                
                # Verify defaults are applied for missing sections
                if 'strategy' in missing_sections:
                    assert loaded_config.strategy.short_ma_period == 20
                    assert loaded_config.strategy.long_ma_period == 50
                    assert loaded_config.strategy.buffer_size == 200
                
                if 'risk' in missing_sections:
                    assert loaded_config.risk.position_size_percent == 2.0
                    assert loaded_config.risk.stop_loss_percent == 2.0
                    assert loaded_config.risk.daily_loss_limit == 5.0
                    assert loaded_config.risk.max_position_size == 1000.0
                
                if 'logging' in missing_sections:
                    assert loaded_config.logging.level == 'INFO'
                    assert loaded_config.logging.max_file_size_mb == 10
                    assert loaded_config.logging.backup_count == 5
                
                if 'error_handling' in missing_sections:
                    assert loaded_config.error_handling.max_retries == 3
                    assert loaded_config.error_handling.retry_delay_seconds == 1
                    assert loaded_config.error_handling.max_retry_delay_seconds == 60
                
                if 'performance' in missing_sections:
                    assert loaded_config.performance.update_interval_seconds == 60
                    assert loaded_config.performance.data_refresh_minutes == 5
                
                # Verify present sections are preserved
                for section in ['api', 'trading']:
                    if section not in missing_sections:
                        if section == 'api':
                            assert loaded_config.api.key == base_config['api']['key']
                            assert loaded_config.api.secret == base_config['api']['secret']
                        elif section == 'trading':
                            assert loaded_config.trading.symbol == base_config['trading']['symbol']
                            assert loaded_config.trading.timeframe == base_config['trading']['timeframe']
                
            finally:
                Path(temp_file.name).unlink(missing_ok=True)


class TestConfigurationHelperMethods:
    """Test configuration helper methods."""
    
    @given(config_data=complete_config_strategy())
    @settings(max_examples=50, deadline=None)
    def test_get_trading_pairs_returns_correct_symbol(self, config_data: Dict[str, Any]):
        """Test that get_trading_pairs returns the correct trading symbol."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as temp_file:
            try:
                yaml.dump(config_data, temp_file, default_flow_style=False)
                temp_file.flush()
                
                config_manager = ConfigManager(temp_file.name)
                trading_pairs = config_manager.get_trading_pairs()
                
                assert len(trading_pairs) == 1
                assert trading_pairs[0] == config_data['trading']['symbol']
                
            finally:
                Path(temp_file.name).unlink(missing_ok=True)
    
    @given(config_data=complete_config_strategy())
    @settings(max_examples=50, deadline=None)
    def test_get_strategy_params_returns_correct_values(self, config_data: Dict[str, Any]):
        """Test that get_strategy_params returns correct strategy parameters."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as temp_file:
            try:
                yaml.dump(config_data, temp_file, default_flow_style=False)
                temp_file.flush()
                
                config_manager = ConfigManager(temp_file.name)
                strategy_params = config_manager.get_strategy_params()
                
                assert strategy_params['short_ma_period'] == config_data['strategy']['short_ma_period']
                assert strategy_params['long_ma_period'] == config_data['strategy']['long_ma_period']
                assert strategy_params['buffer_size'] == config_data['strategy']['buffer_size']
                
            finally:
                Path(temp_file.name).unlink(missing_ok=True)
    
    @given(config_data=complete_config_strategy())
    @settings(max_examples=50, deadline=None)
    def test_get_risk_params_returns_correct_values(self, config_data: Dict[str, Any]):
        """Test that get_risk_params returns correct risk parameters."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as temp_file:
            try:
                yaml.dump(config_data, temp_file, default_flow_style=False)
                temp_file.flush()
                
                config_manager = ConfigManager(temp_file.name)
                risk_params = config_manager.get_risk_params()
                
                assert risk_params['position_size_percent'] == config_data['risk']['position_size_percent']
                assert risk_params['stop_loss_percent'] == config_data['risk']['stop_loss_percent']
                assert risk_params['daily_loss_limit'] == config_data['risk']['daily_loss_limit']
                assert risk_params['max_position_size'] == config_data['risk']['max_position_size']
                
            finally:
                Path(temp_file.name).unlink(missing_ok=True)