"""
Property-based tests for error handling and recovery mechanisms.

Property 13: Error Recovery and Retry
Validates: Requirements 1.5, 7.1, 7.2
"""

import time
from datetime import datetime, timedelta
from hypothesis import given, strategies as st, settings, HealthCheck, assume

from crypto_trading_bot.core.error_handler import (
    ErrorHandler, ErrorCategory, ErrorSeverity, ErrorRecord,
    RetryConfig, ConnectionRecovery, DataValidator, with_retry
)


# Strategies for generating test data
error_messages = st.text(min_size=1, max_size=100, alphabet=st.characters(whitelist_categories=('L', 'N', 'P', 'S')))
retry_counts = st.integers(min_value=0, max_value=10)
delay_values = st.floats(min_value=0.1, max_value=10.0, allow_nan=False, allow_infinity=False)


class TestErrorClassification:
    """Property tests for error classification."""
    
    @given(
        error_type=st.sampled_from([
            'network error', 'connection timeout', 'socket error',
            'rate limit exceeded', '429 too many requests',
            'authentication failed', 'invalid api-key',
            'api error', 'binance exception',
            'validation error', 'invalid format',
            'execution failed', 'order rejected',
            'memory error', 'system failure'
        ])
    )
    @settings(max_examples=50, suppress_health_check=[HealthCheck.too_slow])
    def test_error_classification_deterministic(self, error_type):
        """Property: Same error message should always classify to same category."""
        handler = ErrorHandler()
        
        exception = Exception(error_type)
        
        # Classify twice
        cat1, sev1 = handler.classify_error(exception)
        cat2, sev2 = handler.classify_error(exception)
        
        # Should be deterministic
        assert cat1 == cat2
        assert sev1 == sev2
        
        handler.clear_error_history()
    
    @given(error_msg=error_messages)
    @settings(max_examples=30, suppress_health_check=[HealthCheck.too_slow])
    def test_classification_always_returns_valid_category(self, error_msg):
        """Property: Classification should always return valid category and severity."""
        handler = ErrorHandler()
        
        exception = Exception(error_msg)
        category, severity = handler.classify_error(exception)
        
        # Should be valid enum values
        assert isinstance(category, ErrorCategory)
        assert isinstance(severity, ErrorSeverity)
        
        handler.clear_error_history()


class TestRetryConfig:
    """Property tests for retry configuration."""
    
    @given(
        max_retries=st.integers(min_value=1, max_value=10),
        base_delay=st.floats(min_value=0.1, max_value=5.0, allow_nan=False, allow_infinity=False),
        max_delay=st.floats(min_value=10.0, max_value=300.0, allow_nan=False, allow_infinity=False),
        backoff_multiplier=st.floats(min_value=1.1, max_value=3.0, allow_nan=False, allow_infinity=False)
    )
    @settings(max_examples=30, suppress_health_check=[HealthCheck.too_slow])
    def test_delay_never_exceeds_max(self, max_retries, base_delay, max_delay, backoff_multiplier):
        """Property: Calculated delay should never exceed max_delay."""
        config = RetryConfig(
            max_retries=max_retries,
            base_delay=base_delay,
            max_delay=max_delay,
            backoff_multiplier=backoff_multiplier,
            jitter=False  # Disable jitter for deterministic testing
        )
        
        for attempt in range(max_retries + 5):
            delay = config.calculate_delay(attempt)
            assert delay <= max_delay
    
    @given(
        base_delay=st.floats(min_value=0.1, max_value=5.0, allow_nan=False, allow_infinity=False),
        backoff_multiplier=st.floats(min_value=1.1, max_value=3.0, allow_nan=False, allow_infinity=False)
    )
    @settings(max_examples=30, suppress_health_check=[HealthCheck.too_slow])
    def test_delay_increases_with_attempts(self, base_delay, backoff_multiplier):
        """Property: Delay should increase with each attempt (without jitter)."""
        config = RetryConfig(
            base_delay=base_delay,
            max_delay=1000.0,  # High max to not cap
            backoff_multiplier=backoff_multiplier,
            jitter=False
        )
        
        delays = [config.calculate_delay(i) for i in range(5)]
        
        # Each delay should be >= previous (exponential backoff)
        for i in range(1, len(delays)):
            assert delays[i] >= delays[i-1]


class TestErrorRecording:
    """Property tests for error recording."""
    
    @given(error_count=st.integers(min_value=1, max_value=50))
    @settings(max_examples=20, suppress_health_check=[HealthCheck.too_slow])
    def test_error_count_accurate(self, error_count):
        """Property: Error count should match number of recorded errors."""
        handler = ErrorHandler(max_errors_per_hour=1000)  # High threshold
        
        for i in range(error_count):
            handler.record_error(Exception(f"Test error {i}"))
        
        stats = handler.get_error_stats()
        assert stats['total_errors'] == error_count
        
        handler.clear_error_history()
    
    @given(
        low_count=st.integers(min_value=0, max_value=10),
        medium_count=st.integers(min_value=0, max_value=10),
        high_count=st.integers(min_value=0, max_value=10)
    )
    @settings(max_examples=20, suppress_health_check=[HealthCheck.too_slow])
    def test_severity_counts_accurate(self, low_count, medium_count, high_count):
        """Property: Severity counts should be accurate."""
        handler = ErrorHandler(max_errors_per_hour=1000, critical_error_threshold=1000)
        
        # Record errors with different severities
        for _ in range(low_count):
            handler.record_error(
                Exception("validation error"),  # Will classify as LOW
                severity=ErrorSeverity.LOW
            )
        
        for _ in range(medium_count):
            handler.record_error(
                Exception("network error"),  # Will classify as MEDIUM
                severity=ErrorSeverity.MEDIUM
            )
        
        for _ in range(high_count):
            handler.record_error(
                Exception("execution error"),  # Will classify as HIGH
                severity=ErrorSeverity.HIGH
            )
        
        stats = handler.get_error_stats()
        
        assert stats['by_severity'].get('low', 0) == low_count
        assert stats['by_severity'].get('medium', 0) == medium_count
        assert stats['by_severity'].get('high', 0) == high_count
        
        handler.clear_error_history()


class TestRecoverability:
    """Property tests for error recoverability."""
    
    @given(
        category=st.sampled_from(list(ErrorCategory)),
        severity=st.sampled_from(list(ErrorSeverity))
    )
    @settings(max_examples=50, suppress_health_check=[HealthCheck.too_slow])
    def test_recoverability_consistent(self, category, severity):
        """Property: Recoverability should be consistent for same inputs."""
        handler = ErrorHandler()
        
        result1 = handler.is_recoverable(category, severity)
        result2 = handler.is_recoverable(category, severity)
        
        assert result1 == result2
    
    def test_critical_errors_not_recoverable(self):
        """Property: Critical errors should never be recoverable."""
        handler = ErrorHandler()
        
        for category in ErrorCategory:
            result = handler.is_recoverable(category, ErrorSeverity.CRITICAL)
            assert result == False, f"Critical {category} should not be recoverable"
    
    def test_authentication_errors_not_recoverable(self):
        """Property: Authentication errors should never be recoverable."""
        handler = ErrorHandler()
        
        for severity in [ErrorSeverity.LOW, ErrorSeverity.MEDIUM, ErrorSeverity.HIGH]:
            result = handler.is_recoverable(ErrorCategory.AUTHENTICATION, severity)
            assert result == False, f"Auth error with {severity} should not be recoverable"


class TestShutdownThresholds:
    """Property tests for shutdown thresholds."""
    
    @given(threshold=st.integers(min_value=1, max_value=10))
    @settings(max_examples=20, suppress_health_check=[HealthCheck.too_slow])
    def test_critical_threshold_triggers_shutdown(self, threshold):
        """Property: Exceeding critical threshold should trigger shutdown."""
        handler = ErrorHandler(
            critical_error_threshold=threshold,
            max_errors_per_hour=1000
        )
        
        # Record critical errors up to threshold
        for i in range(threshold):
            handler.record_error(
                Exception(f"Critical error {i}"),
                severity=ErrorSeverity.CRITICAL
            )
        
        # Should have triggered shutdown
        assert handler.should_shutdown() == True
        
        handler.clear_error_history()


class TestDataValidation:
    """Property tests for data validation."""
    
    @given(
        open_price=st.floats(min_value=1.0, max_value=100000.0, allow_nan=False, allow_infinity=False),
        price_range=st.floats(min_value=0.01, max_value=1000.0, allow_nan=False, allow_infinity=False),
        volume=st.floats(min_value=0.0, max_value=1000000.0, allow_nan=False, allow_infinity=False)
    )
    @settings(max_examples=50, suppress_health_check=[HealthCheck.too_slow])
    def test_valid_market_data_passes(self, open_price, price_range, volume):
        """Property: Valid market data should pass validation."""
        handler = ErrorHandler()
        validator = DataValidator(handler)
        
        # Create valid data where high >= low and prices are within range
        low_price = open_price - price_range / 2
        high_price = open_price + price_range / 2
        close_price = open_price + (price_range / 4)  # Within range
        
        # Ensure low is positive
        if low_price <= 0:
            low_price = 0.01
            high_price = low_price + price_range
            open_price = (low_price + high_price) / 2
            close_price = open_price
        
        data = {
            'open': open_price,
            'high': high_price,
            'low': low_price,
            'close': close_price,
            'volume': volume
        }
        
        is_valid, error = validator.validate_market_data(data)
        assert is_valid == True, f"Valid data should pass: {error}"
    
    @given(
        high=st.floats(min_value=1.0, max_value=100.0, allow_nan=False, allow_infinity=False),
        low=st.floats(min_value=101.0, max_value=200.0, allow_nan=False, allow_infinity=False)
    )
    @settings(max_examples=30, suppress_health_check=[HealthCheck.too_slow])
    def test_invalid_high_low_fails(self, high, low):
        """Property: Data with high < low should fail validation."""
        handler = ErrorHandler()
        validator = DataValidator(handler)
        
        # high is less than low (invalid)
        data = {
            'open': (high + low) / 2,
            'high': high,  # Less than low
            'low': low,
            'close': (high + low) / 2,
            'volume': 100.0
        }
        
        is_valid, error = validator.validate_market_data(data)
        assert is_valid == False
        assert "high" in error.lower() or "low" in error.lower()
    
    @given(volume=st.floats(min_value=-1000.0, max_value=-0.01, allow_nan=False, allow_infinity=False))
    @settings(max_examples=30, suppress_health_check=[HealthCheck.too_slow])
    def test_negative_volume_fails(self, volume):
        """Property: Negative volume should fail validation."""
        handler = ErrorHandler()
        validator = DataValidator(handler)
        
        data = {
            'open': 100.0,
            'high': 110.0,
            'low': 90.0,
            'close': 105.0,
            'volume': volume  # Negative
        }
        
        is_valid, error = validator.validate_market_data(data)
        assert is_valid == False
        assert "volume" in error.lower()


class TestConnectionRecovery:
    """Property tests for connection recovery."""
    
    @given(max_attempts=st.integers(min_value=1, max_value=5))
    @settings(max_examples=10, suppress_health_check=[HealthCheck.too_slow])
    def test_successful_reconnect_resets_failures(self, max_attempts):
        """Property: Successful reconnect should reset failure count."""
        handler = ErrorHandler()
        recovery = ConnectionRecovery(handler, max_reconnect_attempts=max_attempts)
        
        # Simulate some failures
        recovery._consecutive_failures = 3
        
        # Successful reconnect
        result = recovery.attempt_reconnect(lambda: True)
        
        assert result == True
        assert recovery._consecutive_failures == 0
        assert recovery._is_connected == True
    
    @given(failures=st.integers(min_value=1, max_value=5))
    @settings(max_examples=10, suppress_health_check=[HealthCheck.too_slow])
    def test_failed_reconnect_increments_failures(self, failures):
        """Property: Failed reconnect should increment failure count."""
        handler = ErrorHandler(max_errors_per_hour=1000)
        recovery = ConnectionRecovery(handler, max_reconnect_attempts=0)  # No retries
        
        initial_failures = recovery._consecutive_failures
        
        # Failed reconnect
        result = recovery.attempt_reconnect(lambda: False)
        
        assert result == False
        assert recovery._consecutive_failures == initial_failures + 1


class TestValidationStats:
    """Property tests for validation statistics."""
    
    @given(
        valid_count=st.integers(min_value=0, max_value=50),
        invalid_count=st.integers(min_value=0, max_value=50)
    )
    @settings(max_examples=20, suppress_health_check=[HealthCheck.too_slow])
    def test_validation_stats_accurate(self, valid_count, invalid_count):
        """Property: Validation stats should accurately reflect validations."""
        assume(valid_count + invalid_count > 0)  # Need at least one validation
        
        handler = ErrorHandler()
        validator = DataValidator(handler)
        
        # Valid data
        valid_data = {
            'open': 100.0, 'high': 110.0, 'low': 90.0,
            'close': 105.0, 'volume': 1000.0
        }
        
        # Invalid data (high < low)
        invalid_data = {
            'open': 100.0, 'high': 80.0, 'low': 120.0,
            'close': 100.0, 'volume': 1000.0
        }
        
        for _ in range(valid_count):
            validator.validate_market_data(valid_data)
        
        for _ in range(invalid_count):
            validator.validate_market_data(invalid_data)
        
        stats = validator.get_validation_stats()
        
        assert stats['total_validations'] == valid_count + invalid_count
        assert stats['validation_errors'] == invalid_count
