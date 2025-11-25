import asyncio
import logging
import traceback
from typing import Any, AsyncContextManager, AsyncIterator, Coroutine

import psycopg
from fastapi import HTTPException, status
from psycopg import AsyncConnection
from psycopg.rows import class_row
from psycopg_pool import AsyncConnectionPool

from ..config import settings
from ..db.database import get_pool, reset_pool

logger = logging.getLogger(__name__)


def _should_retry_connection_error(error: psycopg.Error) -> bool:
    """Check if a psycopg error should trigger a connection retry."""
    # Check for PoolClosed error specifically
    if "PoolClosed" in str(type(error)) or "is already closed" in str(error).lower():
        return True

    error_msg = str(error).lower()
    return any(
        keyword in error_msg
        for keyword in [
            "admin",  # AdminShutdown
            "connection is closed",  # Closed connection
            "terminating connection",  # Connection termination
            "connection reset",  # Connection reset
        ]
    )


def _log_http_exception(http_exc: HTTPException) -> None:
    """Log HTTPException with appropriate level based on status code."""
    client_error_codes = {
        status.HTTP_401_UNAUTHORIZED,
        status.HTTP_403_FORBIDDEN,
        status.HTTP_404_NOT_FOUND,
        status.HTTP_409_CONFLICT,
        status.HTTP_422_UNPROCESSABLE_ENTITY,
    }

    if http_exc.status_code in client_error_codes:
        logger.info(
            f"HTTPException ({http_exc.status_code}: {http_exc.detail}) caught in "
            f"get_db_connection. Propagating to client."
        )
    else:
        logger.warning(
            f"Unhandled HTTPException ({http_exc.status_code}: {http_exc.detail}) caught in "
            f"get_db_connection. Propagating to client.",
            exc_info=True,
        )


async def _handle_connection_retry(attempt: int, max_retries: int, retry_delay: float, error: Exception) -> bool:
    """Handle connection retry logic. Returns True if should continue retrying."""
    if isinstance(error, psycopg.Error) and _should_retry_connection_error(error):
        logger.warning(f"Database connection issue detected on attempt {attempt + 1}: {error}")
        if attempt < max_retries:
            logger.info(
                f"Resetting connection pool and retrying in {retry_delay}s... (attempt {attempt + 1}/{max_retries})"
            )
            await reset_pool()
            await asyncio.sleep(retry_delay)
            return True
    elif isinstance(error, ConnectionError) and attempt < max_retries:
        logger.warning(f"Connection error on attempt {attempt + 1}: {error}. Retrying in {retry_delay}s...")
        await reset_pool()
        await asyncio.sleep(retry_delay)
        return True

    return False


async def _get_pool_connection() -> AsyncContextManager[AsyncConnection]:
    """Get the connection pool and return a connection context manager."""
    pool: AsyncConnectionPool = await get_pool()
    logger.debug("Attempting to acquire connection from pool...")
    return pool.connection()


def get_standalone_db_connection() -> Coroutine[Any, Any, AsyncContextManager[AsyncConnection]]:
    """
    Get a standalone database connection for use outside FastAPI dependency injection.

    Use this in background tasks or other scenarios where you need a database connection
    but can't use the FastAPI Depends() mechanism.

    Usage:
        async with (await get_standalone_db_connection()) as conn:
            await some_operation(conn)
    """
    return _get_pool_connection()


async def get_db_connection() -> AsyncIterator[AsyncConnection]:
    """FastAPI dependency that provides an async database connection from the pool."""
    max_retries = 3
    retry_delay = 1.0

    for attempt in range(max_retries + 1):
        try:
            connection_manager = await _get_pool_connection()

            async with connection_manager as conn:
                # Quick connection health check before use
                if conn.closed:
                    raise psycopg.OperationalError("Connection is closed before use")

                # Set statement timeout for this connection to prevent indefinite hanging
                if settings.QUERY_TIMEOUT_SECONDS:
                    timeout_ms = settings.QUERY_TIMEOUT_SECONDS * 1000
                    await conn.execute(f"SET statement_timeout = {timeout_ms}")
                    logger.debug(f"Set statement_timeout to {settings.QUERY_TIMEOUT_SECONDS}s for connection")

                # Get pool statistics for monitoring
                pool_stats = ""
                try:
                    connection_manager_pool = await get_pool()
                    pool_stats = f"Pool: {connection_manager_pool.get_stats()}"
                except Exception:
                    pool_stats = "Pool stats unavailable"

                logger.debug(
                    f"DB Connection {conn.info.backend_pid} acquired. "
                    f"In transaction: {conn.info.transaction_status.name}. {pool_stats}"
                )

                # Log successful connection (especially after retries)
                if attempt > 0:
                    logger.info(f"Database connection successful after {attempt} retry attempts")

                yield conn
                return  # Successful connection, exit retry loop

        except psycopg.Error as e:
            # Check if this is a connection issue that warrants retry
            if await _handle_connection_retry(attempt, max_retries, retry_delay, e):
                retry_delay *= 2  # Exponential backoff
                continue

            # Re-raise the psycopg.Error to be caught by the app-level handler in main.py.
            logger.error(
                f"psycopg.Error caught within get_db_connection: {e!r}. "
                f"SQLSTATE: {getattr(e, 'sqlstate', 'N/A')}. Re-raising for app-level handler.",
                exc_info=True,
            )
            raise
        except HTTPException as http_exc:
            _log_http_exception(http_exc)
            raise http_exc
        except ConnectionError as e:
            if await _handle_connection_retry(attempt, max_retries, retry_delay, e):
                retry_delay *= 2
                continue

            print(f"Database pool initialization error after {max_retries + 1} attempts: {e}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=f"Database connection pool error: {str(e)}"
            )
        except Exception as e:
            # Log the exception details here
            print(f"Unexpected error getting database pool: {type(e).__name__} - {e}")
            print(traceback.format_exc())
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Database service is currently unavailable: {str(e)}",
            )

    # If we get here, all retries failed
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Database connection failed after multiple retries",
    )


# Example of a dependency that sets a row factory, could be combined or separate
async def get_db_connection_with_class_factory(factory_class):
    async for conn in get_db_connection():
        conn.row_factory = class_row(factory_class)
        yield conn
