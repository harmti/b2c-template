import logging
import os
import traceback
from contextlib import asynccontextmanager
from datetime import datetime

import psycopg
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from psycopg.errors import InterfaceError, InternalError, OperationalError
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from db_api.dbapi import db_get_version as dbapi_get_version
from db_api.dbapi import db_health_check as dbapi_health_check

from .config import settings
from .db.database import close_pool, get_pool
from .db.query_monitor import QueryTimeoutError, set_request_context
from .dependencies.db import get_db_connection
from .routers import (
    clerk_webhooks,  # Import the Clerk webhooks router
    user,  # Import the user router
)
from .version import format_version_string, get_version_info

logger = logging.getLogger(__name__)

# Constants for psycopg_error_handler
SQLSTATE_XE_PREFIX_LENGTH = 5
XE_MAX_ERROR_CODE_EXCLUSIVE = 600


def _handle_xe_sqlstate(sqlstate: str, db_message: str) -> tuple[int, str, bool]:
    """Handles XE prefixed SQLSTATE codes."""
    http_status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    detail_message = "An internal server error occurred."
    is_handled_error_type = False
    try:
        parsed_code = int(sqlstate[2:])
        if (
            status.HTTP_400_BAD_REQUEST <= parsed_code < status.HTTP_500_INTERNAL_SERVER_ERROR
        ):  # Specifically target 4xx client errors
            http_status_code = parsed_code
            detail_message = db_message
            is_handled_error_type = True
        elif (
            status.HTTP_500_INTERNAL_SERVER_ERROR <= parsed_code < XE_MAX_ERROR_CODE_EXCLUSIVE
        ):  # XE codes that are 5xx
            http_status_code = parsed_code
            detail_message = db_message  # For XE 5xx, client can see the message
            logger.warning(f"XE code {sqlstate} mapped to HTTP {http_status_code}. DB message: {db_message}")
        else:  # XE code not in 400-599 range
            logger.warning(
                f"XE code {sqlstate} (parsed: {parsed_code}) is not a standard HTTP error range. Defaulting to 500."
            )
    except ValueError:
        logger.warning(f"ValueError parsing XE code {sqlstate}. DB message: {db_message}. Defaulting to 500.")
    return http_status_code, detail_message, is_handled_error_type


def _handle_known_sqlstate(sqlstate: str, db_message: str) -> tuple[int, str, bool]:
    """Handles known specific SQLSTATE codes."""
    http_status_code = status.HTTP_500_INTERNAL_SERVER_ERROR  # Default if not matched
    detail_message = "An internal server error occurred."
    is_handled_error_type = False

    if sqlstate == "P0002":  # psycopg_errors.NoDataFound -> 404
        http_status_code = status.HTTP_404_NOT_FOUND
        detail_message = db_message
        is_handled_error_type = True
    elif sqlstate == "23505":  # unique_violation -> 409
        http_status_code = status.HTTP_409_CONFLICT
        detail_message = db_message
        is_handled_error_type = True
    elif sqlstate == "23503":  # foreign_key_violation -> 400
        http_status_code = status.HTTP_400_BAD_REQUEST
        detail_message = db_message
        is_handled_error_type = True
    elif sqlstate == "23514":  # check_violation -> 400
        http_status_code = status.HTTP_400_BAD_REQUEST
        detail_message = db_message
        is_handled_error_type = True
    elif sqlstate == "42501":  # insufficient_privilege -> 403
        http_status_code = status.HTTP_403_FORBIDDEN
        detail_message = db_message
        is_handled_error_type = True
    # For other specific SQLSTATEs that map to 4xx, add them here

    return http_status_code, detail_message, is_handled_error_type


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan manager with resilient database startup.

    RESILIENT STARTUP BEHAVIOR:
    - Attempts to initialize database pool during startup
    - If database is unavailable, logs warning but continues startup
    - Application becomes ready to serve requests immediately
    - Database connections attempted on-demand when requests arrive

    PRODUCTION BENEFITS:
    - No container restart cycles due to temporary database outages
    - Application health checks pass even during database maintenance
    - Automatic recovery when database connectivity is restored
    - Graceful degradation with proper 503 responses during outages

    HEALTH CHECK ENDPOINTS:
    - /health: Always returns 200 when application is running
    - /health/db: Returns 200/503 based on actual database connectivity
    """
    # Startup: Try to initialize the database pool, but don't fail if unavailable
    logger.info("Starting REST API...")

    # Log version information at startup
    version_string = format_version_string()
    logger.info(f"REST API {version_string}")

    # In tests, skip pool initialization to avoid event-loop/pool conflicts
    is_pytest = os.getenv("PYTEST_CURRENT_TEST") is not None
    if not settings.TESTING and not is_pytest:
        try:
            await get_pool()
            logger.info("Database connection pool initialized successfully")
        except Exception as e:
            # Log the error but don't prevent startup
            logger.warning(
                f"Failed to initialize database pool during startup: {e}. "
                f"Application will start without database connectivity. "
                f"Database connections will be attempted when needed."
            )
            logger.info("Application started successfully (database will be connected on-demand)")
    else:
        logger.info("TEST/pytest mode detected: skipping database pool initialization at startup")

    yield

    # Shutdown: Close the database pool if it exists
    logger.info("Shutting down REST API...")

    # Close database pool
    try:
        await close_pool()
        logger.info("Database connection pool closed successfully")
    except Exception as e:
        logger.warning(f"Error during database pool cleanup: {e}")
    logger.info("Application shutdown complete")


app = FastAPI(
    title="B2C SaaS Template REST API",
    description="Backend API services for B2C SaaS applications.",
    version="1.0.0",
    lifespan=lifespan,  # Manage application lifespan events
)


# Request context middleware for query monitoring
@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    """Set request context for query monitoring."""
    # Set the request path for query logging context
    request_path = f"{request.method} {request.url.path}"
    set_request_context(request_path)

    response = await call_next(request)
    return response


# Centralized HTTPException handler
@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    log_level = logging.INFO  # Default for known client errors
    exc_info_required = False

    # For specific "expected" client errors, log with INFO and no traceback.
    # For others (especially 5xx or unexpected 4xx), log with WARNING/ERROR and traceback.
    if exc.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
        log_level = logging.ERROR
        exc_info_required = True
        message = f"HTTPException {exc.status_code} occurred: {exc.detail}"
    elif exc.status_code not in (
        status.HTTP_401_UNAUTHORIZED,
        status.HTTP_403_FORBIDDEN,
        status.HTTP_404_NOT_FOUND,
        status.HTTP_409_CONFLICT,
        status.HTTP_422_UNPROCESSABLE_ENTITY,
    ):
        # For less common/unexpected 4xx errors, use WARNING and include traceback
        log_level = logging.WARNING
        exc_info_required = True
        message = f"HTTPException {exc.status_code} occurred: {exc.detail}"
    else:
        # Common client errors (401, 403, 404, 409, 422)
        message = f"Responding with HTTP {exc.status_code}: {exc.detail}"

    logger.log(log_level, message, exc_info=exc_info_required)

    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
    )


# Centralized psycopg.Error handler for the application
@app.exception_handler(psycopg.Error)
async def psycopg_error_handler(request: Request, exc: psycopg.Error):
    # Determine log level for initial entry and details based on TESTING mode
    # For handled errors (non-500) in testing, we might want to use a lower severity.
    # This will be decided after assessing the error type.

    sqlstate = getattr(exc, "sqlstate", None)
    diag_info = getattr(exc, "diag", None)

    if diag_info and hasattr(diag_info, "message_primary") and diag_info.message_primary:
        db_message = diag_info.message_primary
    else:
        db_message = str(exc)  # Fallback if no primary message

    http_status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    detail_message = "An internal server error occurred."
    is_handled_error_type = False  # Flag to see if we mapped it to a non-500

    if sqlstate:
        if isinstance(sqlstate, str) and sqlstate.startswith("XE") and len(sqlstate) == SQLSTATE_XE_PREFIX_LENGTH:
            http_status_code, detail_message, is_handled_error_type = _handle_xe_sqlstate(sqlstate, db_message)
        else:
            # Try handling other known SQLSTATEs
            potential_status, potential_detail, potential_handled = _handle_known_sqlstate(sqlstate, db_message)
            if potential_handled:  # If a known SQLSTATE was handled
                http_status_code = potential_status
                detail_message = potential_detail
                is_handled_error_type = potential_handled
            # If not handled by _handle_known_sqlstate, http_status_code remains 500 and is_handled_error_type False

    # Now, determine logging verbosity based on settings.TESTING and if the error was handled (non-500)
    entry_log_level = logging.ERROR
    details_log_level = logging.ERROR

    if settings.TESTING and is_handled_error_type:
        # For handled errors in testing (4xx responses), demote logs to INFO or DEBUG
        # so they are filtered by the 'app' logger's ERROR level setting.
        entry_log_level = logging.DEBUG
        details_log_level = logging.DEBUG

    # Log entry and details with the determined level
    logger.log(
        entry_log_level,
        f"ENTERED psycopg_error_handler for {request.method} {request.url.path}, "
        f"Exc type: {type(exc).__name__}, Details: {exc!r}",
    )
    logger.log(
        details_log_level,
        f"DB Error details: SQLSTATE='{sqlstate or 'N/A'}', Raw_Message='{str(exc)}', "
        f"Primary_Message_Used='{db_message}'",
    )

    # Conditional logging for unhandled/500 errors (these will use ERROR level as per above default)
    if not is_handled_error_type and sqlstate:  # Unmapped known sqlstate - results in 500
        logger.error(
            f"Unhandled psycopg.Error with known SQLSTATE {sqlstate}. DB message: {db_message}. "
            f"Defaulting to HTTP 500 with generic message."
        )
    elif not is_handled_error_type and not sqlstate:  # No sqlstate available (more generic psycopg.Error)
        logger.error(
            f"Unhandled psycopg.Error without SQLSTATE. DB message: {db_message}. "
            f"Defaulting to HTTP 500 with generic message."
        )

    # Final check: if it's a 500 error, ensure the generic message is used for the client.
    if http_status_code == status.HTTP_500_INTERNAL_SERVER_ERROR:
        detail_message = "An internal server error occurred."
        if not (settings.TESTING and is_handled_error_type):  # Avoid re-logging if already logged as DEBUG in test
            logger.error(
                f"Finalizing HTTP 500 response. Original DB error (if any): SQLSTATE='{sqlstate or 'N/A'}', "
                f"Message='{db_message}'"
            )

    return JSONResponse(status_code=http_status_code, content={"detail": detail_message})


# Query timeout error handler
@app.exception_handler(QueryTimeoutError)
async def query_timeout_error_handler(request: Request, exc: QueryTimeoutError):
    """Handle query timeout errors with appropriate HTTP status and logging."""
    logger.error(
        f"Query timeout on {request.method} {request.url.path}: "
        f"{exc.query_description} exceeded {exc.timeout_seconds}s timeout"
    )

    return JSONResponse(
        status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        content={
            "detail": f"Request timed out - query took longer than {exc.timeout_seconds} seconds to complete",
            "query_description": exc.query_description,
            "timeout_seconds": exc.timeout_seconds,
        },
    )


# Add CORS middleware to allow requests from the frontend
# Add CORS middleware using settings from config
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,  # Frontend URLs from config
    allow_credentials=True,
    allow_methods=["*"],  # Allow all methods
    allow_headers=["*"],  # Allow all headers
)


class TrustedHostMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app: ASGIApp,
        trusted_hosts: list[str] = ["*"],
        www_redirect: bool = True,
    ) -> None:
        super().__init__(app)
        self.trusted_hosts = trusted_hosts
        self.www_redirect = www_redirect

    async def dispatch(self, request, call_next):
        # Get the original protocol (HTTP or HTTPS)
        # Cloud Run sets X-Forwarded-Proto header
        forwarded_proto = request.headers.get("x-forwarded-proto")

        # Update the request scope to use the correct scheme
        if forwarded_proto:
            request.scope["scheme"] = forwarded_proto

        # Proceed with the request
        return await call_next(request)


# Add the middleware to ensure proper protocol handling
app.add_middleware(TrustedHostMiddleware)

# Create a main router for API versioning
api_router = APIRouter()


def _check_env_vars(response: dict):
    """Checks for the presence of required environment variables."""
    response["diagnostics"]["database_url_exists"] = os.environ.get("DATABASE_URL") is not None
    response["diagnostics"]["clerk_secret_key_exists"] = os.environ.get("CLERK_SECRET_KEY") is not None


async def _perform_db_queries(conn, response: dict):
    """Performs database queries for health check diagnostics."""
    # Test basic query using db_api
    try:
        health_result = await dbapi_health_check(conn)
        response["diagnostics"]["query_result"] = str(health_result)
    except Exception as health_error:
        response["diagnostics"]["query_error"] = str(health_error)

    # Try to get database version using db_api
    try:
        version = await dbapi_get_version(conn)
        response["diagnostics"]["db_version"] = str(version)
    except Exception as version_error:
        response["diagnostics"]["db_version_error"] = str(version_error)

    # Check connection info
    try:
        conn_info = conn.info.dsn
        # Sanitize connection info to not expose credentials
        if "@" in conn_info:
            host_part = conn_info.split("@")[1].split("/")[0]
            response["diagnostics"]["connection_host"] = host_part
    except Exception as conn_info_error:
        response["diagnostics"]["connection_info_error"] = str(conn_info_error)


def _handle_db_connection_error(e, response: dict):
    """Handles errors during database connection or query execution."""
    response["status"] = "error"
    response["database"] = "disconnected"
    error_message = f"Database error: {str(e)}"
    error_type_name = type(e).__name__

    if isinstance(e, OperationalError):
        error_message = f"Database operational error: {str(e)}"
        response["error_type"] = "OperationalError"
    elif isinstance(e, InterfaceError):
        error_message = f"Database interface error: {str(e)}"
        response["error_type"] = "InterfaceError"
    elif isinstance(e, InternalError):
        error_message = f"Database internal error: {str(e)}"
        response["error_type"] = "InternalError"
    else:
        error_message = f"Unexpected database connection error: {str(e)}"
        response["error_type"] = error_type_name
        print(f"Health check: Unexpected database error: {error_type_name} - {e}")
        print(traceback.format_exc())

    response["error"] = error_message
    print(f"Health check: {error_message}")


@api_router.get("/health", tags=["Health"])
@api_router.head("/health", tags=["Health"])
async def health_check():
    """
    Basic health check endpoint for the application.
    Returns 200 if the application is running, regardless of database connectivity.
    """
    version_info = get_version_info()

    response = {
        "status": "ok",
        "service": "saas-template-rest-api",
        "version": version_info.app_version,
        "version_info": version_info.to_dict(),
        "timestamp": datetime.now().isoformat(),
        "diagnostics": {},
    }

    # Check environment variables
    _check_env_vars(response)

    return response


@api_router.get("/version", tags=["Health"])
async def version_endpoint():
    """
    Get detailed version information about the API.
    """
    version_info = get_version_info()

    return {
        "service": "saas-template-rest-api",
        "version_string": format_version_string(),
        **version_info.to_dict(),
        "timestamp": datetime.now().isoformat(),
    }


@api_router.get("/health/db", tags=["Health"])
@api_router.head("/health/db", tags=["Health"])
async def db_health_check(db: psycopg.AsyncConnection = Depends(get_db_connection)):
    """
    Database health check endpoint.
    Returns 200 if database is accessible, 503 if not.
    This endpoint tests actual database connectivity.
    """
    version_info = get_version_info()

    response = {
        "status": "unknown",
        "service": "saas-template-rest-api-database",
        "version": version_info.app_version,
        "version_info": version_info.to_dict(),
        "timestamp": datetime.now().isoformat(),
        "diagnostics": {},
    }

    try:
        # Check environment variables
        _check_env_vars(response)

        # Use injected DB connection (overridable in tests)
        await _perform_db_queries(db, response)
        response["status"] = "ok"
        response["diagnostics"]["database_status"] = "connected"
        response["database"] = "connected"

        return response

    except HTTPException as http_exc:
        # Database connection failed
        response["status"] = "unhealthy"
        response["diagnostics"]["database_status"] = "disconnected"
        response["diagnostics"]["error"] = http_exc.detail

        # Return 503 Service Unavailable for database issues
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=response)

    except Exception as e:
        # Handle unexpected errors
        _handle_db_connection_error(e, response)
        response["status"] = "unhealthy"
        response["diagnostics"]["database_status"] = "error"

        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=response)


# Include specific routers into the main API router
api_router.include_router(user.router, prefix="/users", tags=["Users"])

# Include the Clerk webhooks router
api_router.include_router(clerk_webhooks.router, prefix="/webhooks", tags=["Webhooks"])

# Include the main API router into the FastAPI app with the global prefix
app.include_router(api_router, prefix="/api/v1")
