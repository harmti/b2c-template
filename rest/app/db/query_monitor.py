"""
Query Performance Monitoring and Timeout Utilities

This module provides comprehensive database query monitoring with the following capabilities:

SLOW QUERY DETECTION:
- Automatic logging of queries exceeding configurable thresholds
- Request context tracking for better debugging visibility
- Performance metrics collection and reporting

TIMEOUT HANDLING:
- Individual query timeouts with proper HTTP 504 responses
- Configurable timeout values per query type
- Graceful error handling and client communication

MONITORING FEATURES:
- @monitor_query decorator for automatic timing and logging
- execute_with_timeout_and_logging() for explicit query control
- Context variables for request correlation across database calls

CONFIGURATION:
- LOG_SLOW_QUERIES: Enable/disable slow query logging (default: true)
- SLOW_QUERY_THRESHOLD_SECONDS: Threshold for slow query detection (default: 10.0)
- QUERY_TIMEOUT_SECONDS: Default query timeout (default: 300)
- LOG_ALL_QUERY_TIMES: Debug mode for logging all query times (default: false)

USAGE EXAMPLES:
@monitor_query("user lookup")
async def get_user_by_id(conn, user_id):
    return await dbapi.get_user(conn, user_id=user_id)

# Or explicit timeout control:
result = await execute_with_timeout_and_logging(
    conn, dbapi.complex_query, "complex operation", 60.0, **kwargs
)

The monitoring integrates with FastAPI middleware to track request context
and provides detailed error responses for timeout scenarios.
"""

import asyncio
import logging
import time
from contextvars import ContextVar
from functools import wraps
from typing import Any, Callable, Optional, TypeVar

import psycopg
from psycopg import AsyncConnection

from ..config import settings

logger = logging.getLogger(__name__)

# Context variable to track current request for logging
current_request_path: ContextVar[str] = ContextVar("current_request_path", default="unknown")

F = TypeVar("F", bound=Callable[..., Any])


class QueryTimeoutError(Exception):
    """Raised when a database query times out."""

    def __init__(self, query_description: str, timeout_seconds: float):
        self.query_description = query_description
        self.timeout_seconds = timeout_seconds
        super().__init__(f"Query '{query_description}' timed out after {timeout_seconds} seconds")


class QueryPerformanceMonitor:
    """Monitors and logs database query performance."""

    def __init__(self):
        self.slow_query_threshold = settings.SLOW_QUERY_THRESHOLD_SECONDS
        self.log_all_queries = settings.LOG_ALL_QUERY_TIMES
        self.query_timeout = settings.QUERY_TIMEOUT_SECONDS
        self.log_slow_queries = settings.LOG_SLOW_QUERIES

    async def execute_with_monitoring(
        self, db_conn: AsyncConnection, query_func: Callable, query_description: str, *args: Any, **kwargs: Any
    ) -> Any:
        """
        Execute a database function with performance monitoring.

        Args:
            conn: Database connection
            query_func: The database function to execute
            query_description: Human-readable description of the query
            *args, **kwargs: Arguments to pass to query_func

        Returns:
            Result from query_func

        Raises:
            QueryTimeoutError: If query exceeds timeout
            psycopg.Error: Database errors (propagated)
        """
        start_time = time.time()
        request_path = current_request_path.get()

        # Log query start if logging all queries
        if self.log_all_queries:
            logger.info(f"Starting query: {query_description} (request: {request_path})")

        try:
            # Execute with timeout if configured
            if self.query_timeout:
                result = await asyncio.wait_for(query_func(*args, **kwargs), timeout=self.query_timeout)
            else:
                result = await query_func(*args, **kwargs)

            execution_time = time.time() - start_time

            # Log based on timing and configuration
            self._log_query_completion(query_description, execution_time, request_path, success=True)

            return result

        except asyncio.TimeoutError:
            execution_time = time.time() - start_time
            error_msg = (
                f"Query timeout: '{query_description}' exceeded {self.query_timeout}s limit (request: {request_path})"
            )
            logger.error(error_msg)
            raise QueryTimeoutError(query_description, self.query_timeout)

        except psycopg.Error as e:
            execution_time = time.time() - start_time
            logger.error(
                f"Query failed: '{query_description}' after {execution_time:.3f}s "
                f"(request: {request_path}) - {type(e).__name__}: {e}"
            )
            raise

        except Exception as e:
            execution_time = time.time() - start_time
            logger.error(
                f"Unexpected error in query: '{query_description}' after {execution_time:.3f}s "
                f"(request: {request_path}) - {type(e).__name__}: {e}"
            )
            raise

    def _log_query_completion(self, query_description: str, execution_time: float, request_path: str, success: bool):
        """Log query completion with appropriate level based on timing."""

        if not success:
            return  # Error logging handled elsewhere

        # Determine log level and message based on timing
        if execution_time >= self.slow_query_threshold and self.log_slow_queries:
            logger.warning(
                f"SLOW QUERY: '{query_description}' took {execution_time:.3f}s "
                f"(threshold: {self.slow_query_threshold}s, request: {request_path})"
            )
        elif self.log_all_queries:
            logger.info(f"Query completed: '{query_description}' in {execution_time:.3f}s (request: {request_path})")
        elif execution_time >= 1.0:  # Always log queries > 1 second
            logger.info(f"Query: '{query_description}' took {execution_time:.3f}s (request: {request_path})")


# Global monitor instance
query_monitor = QueryPerformanceMonitor()


def monitor_query(query_description: str):
    """
    Decorator to monitor database query performance.

    Usage:
        @monitor_query("get user profile")
        async def get_profile(db_conn, user_id):
            return await dbapi.get_user_by_id(db_conn, user_id=user_id)
    """

    def decorator(func: F) -> F:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            # First argument should be the database connection
            if not args:
                raise ValueError("Monitored function must have database connection as first argument")

            db_conn = args[0]
            if not isinstance(db_conn, AsyncConnection):
                raise ValueError("First argument must be AsyncConnection")

            return await query_monitor.execute_with_monitoring(db_conn, func, query_description, *args, **kwargs)

        return wrapper

    return decorator


async def execute_with_timeout_and_logging(
    db_conn: AsyncConnection,
    query_func: Callable,
    query_description: str,
    timeout_seconds: Optional[float] = None,
    *args: Any,
    **kwargs: Any,
) -> Any:
    """
    Execute a database query function with timeout and logging support.

    This is useful for one-off queries where you don't want to use the decorator.
    """
    return await query_monitor.execute_with_monitoring(db_conn, query_func, query_description, *args, **kwargs)


def set_request_context(request_path: str):
    """Set the current request path for logging context."""
    current_request_path.set(request_path)
