"""
Error handling and recovery mechanisms for the crypto trading bot.

This module provides centralized error handling, retry logic with exponential backoff,
connection recovery, and graceful shutdown mechanisms.
"""

import time
import random
import signal
import sys
from typing import Callable, Any, Optional, Dict, List, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
from functools import wraps

from crypto_trading_bot.utils.logger import get_logger, get_trading_activity_logger


class ErrorSeverity(Enum):
    """Severity levels for errors."""
    LOW = "low"           # Recoverable, continue operation
    MEDIUM = "medium"     # Recoverable with retry
    HIGH = "high"         # May require intervention
    CRITICAL = "critical" # Requires shutdown


class ErrorCategory(Enum):
    """Categories of errors."""
    NETWORK = "network"
    API = "api"
    RATE_LIMIT = "rate_limit"
    AUTHENTICATION = "authentication"
    DATA_VALIDATION = "data_validation"
    EXECUTION = "execution"
    SYSTEM = "system"
    UNKNOWN = "unknown"


@dataclass
class ErrorRecord:
    """Record of an error occurrence."""
    timestamp: datetime
    category: ErrorCategory
    severity: ErrorSeverity
    message: str
    exception_type: str
    recoverable: bool
    retry_count: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)


class RetryConfig:
    """Configuration for retry behavior."""
    
    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        backoff_multiplier: float = 2.0,
        jitter: bool = True
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.backoff_multiplier = backoff_multiplier
        self.jitter = jitter
    
    def calculate_delay(self, attempt: int) -> float:
        """Calculate delay for a given retry attempt."""
        delay = self.base_delay * (self.backoff_multiplier ** attempt)
        delay = min(delay, self.max_delay)
        
        if self.jitter:
            jitter_amount = random.uniform(0.1, 0.5) * delay
            delay += jitter_amount
        
        return delay


class ErrorHandler:
    """
    Centralized error handling and recovery system.
    
    Provides error classification, retry logic, connection recovery,
    and graceful shutdown mechanisms.
    """
    
    # Default retry configs for different error categories
    DEFAULT_RETRY_CONFIGS = {
        ErrorCategory.NETWORK: RetryConfig(max_retries=5, base_delay=2.0, max_delay=120.0),
        ErrorCategory.RATE_LIMIT: RetryConfig(max_retries=3, base_delay=5.0, max_delay=300.0),
        ErrorCategory.API: RetryConfig(max_retries=3, base_delay=1.0, max_delay=30.0),
        ErrorCategory.DATA_VALIDATION: RetryConfig(max_retries=1, base_delay=0.5, max_delay=5.0),
        ErrorCategory.EXECUTION: RetryConfig(max_retries=2, base_delay=1.0, max_delay=10.0),
    }
    
    def __init__(
        self,
        max_errors_per_hour: int = 100,
        critical_error_threshold: int = 5,
        shutdown_callback: Optional[Callable] = None
    ):
        """
        Initialize the error handler.
        
        Args:
            max_errors_per_hour: Maximum errors before triggering shutdown
            critical_error_threshold: Number of critical errors before shutdown
            shutdown_callback: Callback function for graceful shutdown
        """
        self.logger = get_logger(__name__)
        self.activity_logger = get_trading_activity_logger()
        
        self.max_errors_per_hour = max_errors_per_hour
        self.critical_error_threshold = critical_error_threshold
        self.shutdown_callback = shutdown_callback
        
        # Error tracking
        self._error_history: List[ErrorRecord] = []
        self._critical_error_count = 0
        self._shutdown_requested = False
        
        # Custom retry configs
        self._retry_configs: Dict[ErrorCategory, RetryConfig] = dict(self.DEFAULT_RETRY_CONFIGS)
        
        # Setup signal handlers for graceful shutdown
        self._setup_signal_handlers()
        
        self.logger.info("ErrorHandler initialized")
    
    def _setup_signal_handlers(self) -> None:
        """Setup signal handlers for graceful shutdown."""
        try:
            signal.signal(signal.SIGINT, self._signal_handler)
            signal.signal(signal.SIGTERM, self._signal_handler)
        except (ValueError, OSError):
            # Signal handling may not work in all environments
            self.logger.warning("Could not setup signal handlers")
    
    def _signal_handler(self, signum, frame) -> None:
        """Handle shutdown signals."""
        self.logger.warning(f"Received signal {signum}, initiating graceful shutdown...")
        self._shutdown_requested = True
        
        if self.shutdown_callback:
            self.shutdown_callback()
    
    def classify_error(self, exception: Exception) -> Tuple[ErrorCategory, ErrorSeverity]:
        """
        Classify an exception into category and severity.
        
        Args:
            exception: The exception to classify
            
        Returns:
            Tuple of (ErrorCategory, ErrorSeverity)
        """
        error_str = str(exception).lower()
        exception_type = type(exception).__name__
        
        # Network errors
        if any(term in error_str for term in ['network', 'connection', 'timeout', 'socket']):
            return ErrorCategory.NETWORK, ErrorSeverity.MEDIUM
        
        # Rate limit errors
        if any(term in error_str for term in ['rate limit', '429', 'too many requests']):
            return ErrorCategory.RATE_LIMIT, ErrorSeverity.MEDIUM
        
        # Authentication errors
        if any(term in error_str for term in ['authentication', 'api-key', 'signature', 'unauthorized', '401']):
            return ErrorCategory.AUTHENTICATION, ErrorSeverity.CRITICAL
        
        # API errors
        if any(term in error_str for term in ['api', 'binance', 'request']):
            return ErrorCategory.API, ErrorSeverity.MEDIUM
        
        # Data validation errors
        if any(term in error_str for term in ['validation', 'invalid', 'parse', 'format']):
            return ErrorCategory.DATA_VALIDATION, ErrorSeverity.LOW
        
        # Execution errors
        if any(term in error_str for term in ['execution', 'order', 'trade', 'balance']):
            return ErrorCategory.EXECUTION, ErrorSeverity.HIGH
        
        # System errors
        if any(term in error_str for term in ['memory', 'disk', 'system', 'os']):
            return ErrorCategory.SYSTEM, ErrorSeverity.CRITICAL
        
        return ErrorCategory.UNKNOWN, ErrorSeverity.MEDIUM
    
    def is_recoverable(self, category: ErrorCategory, severity: ErrorSeverity) -> bool:
        """
        Determine if an error is recoverable.
        
        Args:
            category: Error category
            severity: Error severity
            
        Returns:
            True if error is recoverable
        """
        # Critical errors are not recoverable
        if severity == ErrorSeverity.CRITICAL:
            return False
        
        # Authentication errors are not recoverable without intervention
        if category == ErrorCategory.AUTHENTICATION:
            return False
        
        return True
    
    def record_error(
        self,
        exception: Exception,
        category: Optional[ErrorCategory] = None,
        severity: Optional[ErrorSeverity] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ErrorRecord:
        """
        Record an error occurrence.
        
        Args:
            exception: The exception that occurred
            category: Error category (auto-classified if not provided)
            severity: Error severity (auto-classified if not provided)
            metadata: Additional metadata
            
        Returns:
            ErrorRecord for the error
        """
        # Auto-classify if not provided
        if category is None or severity is None:
            auto_category, auto_severity = self.classify_error(exception)
            category = category or auto_category
            severity = severity or auto_severity
        
        recoverable = self.is_recoverable(category, severity)
        
        record = ErrorRecord(
            timestamp=datetime.now(),
            category=category,
            severity=severity,
            message=str(exception),
            exception_type=type(exception).__name__,
            recoverable=recoverable,
            metadata=metadata or {}
        )
        
        self._error_history.append(record)
        
        # Track critical errors
        if severity == ErrorSeverity.CRITICAL:
            self._critical_error_count += 1
        
        # Log the error
        self.activity_logger.log_error(
            error_type=f"{category.value}_{severity.value}",
            message=str(exception),
            metadata={
                'exception_type': record.exception_type,
                'recoverable': recoverable,
                **(metadata or {})
            }
        )
        
        # Check if we should shutdown
        self._check_error_thresholds()
        
        return record
    
    def _check_error_thresholds(self) -> None:
        """Check if error thresholds have been exceeded."""
        # Check critical error threshold
        if self._critical_error_count >= self.critical_error_threshold:
            self.logger.critical(
                f"Critical error threshold exceeded ({self._critical_error_count} errors). "
                "Initiating shutdown..."
            )
            self._initiate_shutdown("Critical error threshold exceeded")
            return
        
        # Check hourly error rate
        one_hour_ago = datetime.now() - timedelta(hours=1)
        recent_errors = [e for e in self._error_history if e.timestamp > one_hour_ago]
        
        if len(recent_errors) >= self.max_errors_per_hour:
            self.logger.critical(
                f"Hourly error threshold exceeded ({len(recent_errors)} errors). "
                "Initiating shutdown..."
            )
            self._initiate_shutdown("Hourly error threshold exceeded")
    
    def _initiate_shutdown(self, reason: str) -> None:
        """Initiate graceful shutdown."""
        self._shutdown_requested = True
        self.logger.critical(f"Shutdown initiated: {reason}")
        
        if self.shutdown_callback:
            self.shutdown_callback()
    
    def should_shutdown(self) -> bool:
        """Check if shutdown has been requested."""
        return self._shutdown_requested
    
    def get_retry_config(self, category: ErrorCategory) -> RetryConfig:
        """Get retry configuration for an error category."""
        return self._retry_configs.get(category, RetryConfig())
    
    def set_retry_config(self, category: ErrorCategory, config: RetryConfig) -> None:
        """Set custom retry configuration for an error category."""
        self._retry_configs[category] = config
    
    def get_error_stats(self) -> Dict[str, Any]:
        """
        Get error statistics.
        
        Returns:
            Dictionary with error statistics
        """
        one_hour_ago = datetime.now() - timedelta(hours=1)
        recent_errors = [e for e in self._error_history if e.timestamp > one_hour_ago]
        
        # Count by category
        category_counts = {}
        for error in recent_errors:
            cat = error.category.value
            category_counts[cat] = category_counts.get(cat, 0) + 1
        
        # Count by severity
        severity_counts = {}
        for error in recent_errors:
            sev = error.severity.value
            severity_counts[sev] = severity_counts.get(sev, 0) + 1
        
        return {
            'total_errors': len(self._error_history),
            'errors_last_hour': len(recent_errors),
            'critical_errors': self._critical_error_count,
            'by_category': category_counts,
            'by_severity': severity_counts,
            'shutdown_requested': self._shutdown_requested
        }
    
    def clear_error_history(self) -> None:
        """Clear error history (for testing/reset)."""
        self._error_history.clear()
        self._critical_error_count = 0
        self._shutdown_requested = False


def with_retry(
    error_handler: ErrorHandler,
    category: ErrorCategory = ErrorCategory.UNKNOWN,
    on_retry: Optional[Callable[[int, Exception], None]] = None
):
    """
    Decorator for adding retry logic to functions.
    
    Args:
        error_handler: ErrorHandler instance
        category: Error category for retry config
        on_retry: Optional callback called on each retry
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            config = error_handler.get_retry_config(category)
            last_exception = None
            
            for attempt in range(config.max_retries + 1):
                try:
                    return func(*args, **kwargs)
                    
                except Exception as e:
                    last_exception = e
                    error_category, severity = error_handler.classify_error(e)
                    
                    # Record the error
                    record = error_handler.record_error(
                        e,
                        category=error_category,
                        severity=severity,
                        metadata={'attempt': attempt + 1, 'function': func.__name__}
                    )
                    
                    # Check if recoverable and should retry
                    if not record.recoverable or attempt >= config.max_retries:
                        raise
                    
                    # Check if shutdown requested
                    if error_handler.should_shutdown():
                        raise
                    
                    # Calculate delay and wait
                    delay = config.calculate_delay(attempt)
                    
                    if on_retry:
                        on_retry(attempt + 1, e)
                    
                    error_handler.logger.info(
                        f"Retry {attempt + 1}/{config.max_retries} for {func.__name__} "
                        f"after {delay:.2f}s delay"
                    )
                    
                    time.sleep(delay)
            
            # Should not reach here, but just in case
            if last_exception:
                raise last_exception
        
        return wrapper
    return decorator


class ConnectionRecovery:
    """
    Connection recovery manager for API connections.
    
    Handles reconnection attempts with backoff and health monitoring.
    """
    
    def __init__(
        self,
        error_handler: ErrorHandler,
        max_reconnect_attempts: int = 10,
        health_check_interval: float = 60.0
    ):
        """
        Initialize connection recovery manager.
        
        Args:
            error_handler: ErrorHandler instance
            max_reconnect_attempts: Maximum reconnection attempts
            health_check_interval: Interval between health checks (seconds)
        """
        self.error_handler = error_handler
        self.max_reconnect_attempts = max_reconnect_attempts
        self.health_check_interval = health_check_interval
        self.logger = get_logger(__name__)
        
        self._last_health_check = datetime.now()
        self._consecutive_failures = 0
        self._is_connected = False
    
    def attempt_reconnect(
        self,
        connect_func: Callable[[], bool],
        disconnect_func: Optional[Callable[[], None]] = None
    ) -> bool:
        """
        Attempt to reconnect with exponential backoff.
        
        Args:
            connect_func: Function to establish connection (returns True on success)
            disconnect_func: Optional function to disconnect before reconnecting
            
        Returns:
            True if reconnection successful
        """
        config = RetryConfig(
            max_retries=self.max_reconnect_attempts,
            base_delay=2.0,
            max_delay=300.0,
            backoff_multiplier=2.0
        )
        
        for attempt in range(config.max_retries + 1):
            try:
                # Disconnect first if function provided
                if disconnect_func and self._is_connected:
                    try:
                        disconnect_func()
                    except Exception:
                        pass
                
                self.logger.info(f"Reconnection attempt {attempt + 1}/{config.max_retries + 1}")
                
                if connect_func():
                    self._is_connected = True
                    self._consecutive_failures = 0
                    self.logger.info("Reconnection successful")
                    return True
                    
            except Exception as e:
                self.error_handler.record_error(
                    e,
                    category=ErrorCategory.NETWORK,
                    metadata={'reconnect_attempt': attempt + 1}
                )
            
            # Check if shutdown requested
            if self.error_handler.should_shutdown():
                return False
            
            # Wait before next attempt
            if attempt < config.max_retries:
                delay = config.calculate_delay(attempt)
                self.logger.info(f"Waiting {delay:.2f}s before next reconnection attempt")
                time.sleep(delay)
        
        self._consecutive_failures += 1
        self.logger.error(f"Reconnection failed after {config.max_retries + 1} attempts")
        return False
    
    def should_check_health(self) -> bool:
        """Check if it's time for a health check."""
        elapsed = (datetime.now() - self._last_health_check).total_seconds()
        return elapsed >= self.health_check_interval
    
    def perform_health_check(self, health_func: Callable[[], bool]) -> bool:
        """
        Perform a health check.
        
        Args:
            health_func: Function that returns True if healthy
            
        Returns:
            True if healthy
        """
        self._last_health_check = datetime.now()
        
        try:
            is_healthy = health_func()
            
            if is_healthy:
                self._consecutive_failures = 0
            else:
                self._consecutive_failures += 1
            
            return is_healthy
            
        except Exception as e:
            self._consecutive_failures += 1
            self.error_handler.record_error(
                e,
                category=ErrorCategory.NETWORK,
                severity=ErrorSeverity.MEDIUM,
                metadata={'health_check': True}
            )
            return False
    
    def get_connection_status(self) -> Dict[str, Any]:
        """Get connection status information."""
        return {
            'is_connected': self._is_connected,
            'consecutive_failures': self._consecutive_failures,
            'last_health_check': self._last_health_check.isoformat(),
            'health_check_interval': self.health_check_interval
        }


class DataValidator:
    """
    Data validation with error recovery.
    
    Validates incoming data and handles invalid data gracefully.
    """
    
    def __init__(self, error_handler: ErrorHandler):
        """
        Initialize data validator.
        
        Args:
            error_handler: ErrorHandler instance
        """
        self.error_handler = error_handler
        self.logger = get_logger(__name__)
        
        self._validation_errors = 0
        self._total_validations = 0
    
    def validate_market_data(self, data: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """
        Validate market data.
        
        Args:
            data: Market data dictionary
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        self._total_validations += 1
        
        try:
            # Check required fields
            required_fields = ['open', 'high', 'low', 'close', 'volume']
            for field in required_fields:
                if field not in data:
                    self._validation_errors += 1
                    return False, f"Missing required field: {field}"
            
            # Validate price relationships
            open_price = float(data['open'])
            high_price = float(data['high'])
            low_price = float(data['low'])
            close_price = float(data['close'])
            
            if high_price < low_price:
                self._validation_errors += 1
                return False, "High price less than low price"
            
            if open_price > high_price or open_price < low_price:
                self._validation_errors += 1
                return False, "Open price outside high-low range"
            
            if close_price > high_price or close_price < low_price:
                self._validation_errors += 1
                return False, "Close price outside high-low range"
            
            # Validate volume
            volume = float(data['volume'])
            if volume < 0:
                self._validation_errors += 1
                return False, "Negative volume"
            
            return True, None
            
        except (ValueError, TypeError) as e:
            self._validation_errors += 1
            self.error_handler.record_error(
                e,
                category=ErrorCategory.DATA_VALIDATION,
                severity=ErrorSeverity.LOW
            )
            return False, f"Data type error: {e}"
    
    def validate_order_response(self, response: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """
        Validate order response from API.
        
        Args:
            response: Order response dictionary
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        self._total_validations += 1
        
        try:
            # For testnet, empty response is valid
            if not response:
                return True, None
            
            # Check for error in response
            if 'code' in response and response['code'] < 0:
                self._validation_errors += 1
                return False, f"API error: {response.get('msg', 'Unknown error')}"
            
            return True, None
            
        except Exception as e:
            self._validation_errors += 1
            return False, f"Validation error: {e}"
    
    def get_validation_stats(self) -> Dict[str, Any]:
        """Get validation statistics."""
        error_rate = (self._validation_errors / self._total_validations * 100 
                     if self._total_validations > 0 else 0)
        
        return {
            'total_validations': self._total_validations,
            'validation_errors': self._validation_errors,
            'error_rate_percent': error_rate
        }
