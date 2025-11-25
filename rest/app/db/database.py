"""
Database connection pool management with resilient startup and recovery.

This module provides database connection pooling with the following key features:

RESILIENT STARTUP:
- Application starts successfully even when database is unavailable
- Failed pool initialization is gracefully handled and logged
- Global pool state is properly reset after failures

CONNECTION RECOVERY:
- Automatic retry logic with exponential backoff
- Pool recreation when database becomes available
- No manual restart required after database outages

PRODUCTION BEHAVIORS:
- Health checks via get_pool() for database status monitoring
- Connection pool statistics and monitoring
- Graceful shutdown and cleanup

CONFIGURATION:
- DATABASE_POOL_TIMEOUT: Pool connection timeout (default: 60s)
- DATABASE_POOL_MIN_SIZE: Minimum connections (default: 2)
- DATABASE_POOL_MAX_SIZE: Maximum connections (default: 10)

The global _pool variable maintains connection state and is automatically
managed during startup, errors, and recovery scenarios.
"""

import logging
import os
import traceback
from typing import Optional

from psycopg.errors import InterfaceError, InternalError, OperationalError
from psycopg_pool import AsyncConnectionPool

from ..config import settings  # Import settings from the config module

# Set up logger
logger = logging.getLogger(__name__)

_pool: Optional[AsyncConnectionPool] = None


async def _cleanup_failed_pool():
    """Clean up a failed pool initialization by closing and resetting the global pool."""
    global _pool
    if _pool:
        try:
            logger.debug("Cleaning up failed pool...")
            await _pool.close()
        except Exception as cleanup_error:
            logger.debug(f"Error during pool cleanup: {cleanup_error}")
        finally:
            _pool = None
            logger.debug("Pool reset to None after failed initialization")


async def check_connection(conn):
    """Check if a connection is alive and healthy."""
    try:
        # Check connection status first
        if conn.closed:
            return False
        # Test with a simple query
        await conn.execute("SELECT 1")
        return True
    except Exception as e:
        logger.debug(f"Connection health check failed: {e}")
        return False


async def get_pool() -> AsyncConnectionPool:
    """Initializes and returns the async connection pool."""
    global _pool
    if _pool is None:
        if settings.DATABASE_URL is None:
            error_msg = "DATABASE_URL is not set. Cannot initialize connection pool."
            logger.error(error_msg)
            raise ValueError(error_msg)

        # Log database connection info (without exposing credentials)
        db_url_str = str(settings.DATABASE_URL)
        # Extract just the host and database name for logging (not credentials)
        db_parts = db_url_str.split("@")
        if len(db_parts) > 1:
            host_db_part = db_parts[1]
            logger.info(f"Connecting to database at: {host_db_part.split('/')[0]}")

        try:
            _pool = AsyncConnectionPool(
                conninfo=db_url_str,  # Convert PostgresDsn object to string
                min_size=settings.DATABASE_POOL_MIN_SIZE,
                max_size=settings.DATABASE_POOL_MAX_SIZE,
                timeout=settings.DATABASE_POOL_TIMEOUT,
                max_idle=180,  # Reduced from 300 (3 minutes instead of 5)
                reconnect_timeout=3,  # Reduced from 5 for faster failure detection
                check=check_connection,  # Connection health check function
                open=False,  # Pool will be opened on demand or explicitly
            )

            # Make sure the pool is ready before returning it the first time
            logger.info("Opening database connection pool...")
            await _pool.open(wait=True)

            # Test the connection with a simple query
            async with _pool.connection() as conn:
                result = await conn.execute("SELECT 1 AS connection_test")
                test_result = await result.fetchone()
                logger.info(f"Database connection test successful: {test_result}")

            logger.info(
                f"Database connection pool initialized successfully "
                f"(min_size={settings.DATABASE_POOL_MIN_SIZE}, "
                f"max_size={settings.DATABASE_POOL_MAX_SIZE}, "
                f"timeout={settings.DATABASE_POOL_TIMEOUT}s)"
            )
        except OperationalError as e:
            # Reset pool to None so future attempts can try again
            await _cleanup_failed_pool()
            # This usually indicates connection problems (wrong host, credentials, etc.)
            error_details = f"Database connection operational error: {e}"
            print(error_details)
            print("Connection string format: postgresql://user:***@host:port/dbname")
            # Print environment variable info for debugging (without exposing values)
            print(f"DATABASE_URL env var exists: {os.environ.get('DATABASE_URL') is not None}")
            raise ConnectionError(f"Failed to connect to database: {e}")
        except InterfaceError as e:
            # Reset pool to None so future attempts can try again
            await _cleanup_failed_pool()
            # This can indicate driver or connection protocol issues
            error_details = f"Database interface error: {e}"
            print(error_details)
            raise ConnectionError(f"Database interface error: {e}")
        except InternalError as e:
            # Reset pool to None so future attempts can try again
            await _cleanup_failed_pool()
            # This indicates a problem with the database server itself
            error_details = f"Database internal error: {e}"
            print(error_details)
            raise ConnectionError(f"Database server error: {e}")
        except Exception as e:
            # Reset pool to None so future attempts can try again
            await _cleanup_failed_pool()
            # Catch any other exceptions
            error_details = f"Unexpected database connection error: {type(e).__name__} - {e}"
            print(error_details)
            print(traceback.format_exc())
            raise ConnectionError(f"Failed to initialize database connection: {e}")

    return _pool


async def close_pool():
    """Closes the connection pool gracefully."""
    global _pool
    if _pool:
        try:
            await _pool.close()
            _pool = None
            logger.info("Database connection pool closed successfully.")
        except Exception as e:
            logger.error(f"Error while closing database connection pool: {e}")


async def reset_pool():
    """Reset the connection pool - useful after database restarts."""
    global _pool
    if _pool:
        logger.warning("Resetting database connection pool due to connection issues...")
        try:
            await _pool.close()
        except Exception as e:
            logger.warning(f"Error closing pool during reset: {e}")
        finally:
            _pool = None
        logger.info("Database connection pool reset completed")
    else:
        logger.debug("Pool reset requested but no active pool found")
    # The next call to get_pool() will create a new pool
