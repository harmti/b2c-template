import logging
import os
import sys
import time
import traceback  # Added for more detailed error logging in fixture
from pathlib import Path

import docker  # Import the docker library
import psycopg  # Import psycopg v3
import pytest
import pytest_asyncio  # Import the asyncio plugin fixtures
import sqlparse  # Added import
from db_utils import hybrid_row_factory

# from db_utils.models import BaseModel # <-- REMOVE THIS LINE
from psycopg.rows import (  # Import row factories
    dict_row,
)


def find_project_root():
    """Find the project root by looking for Makefile."""
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "Makefile").exists():
            return str(parent)
    return None


def pytest_configure(config):  # noqa: ARG001
    """Prevent direct pytest usage from test directories."""

    # Allow if run from Makefile
    if os.getenv("MAKEFILE_RUNNING") == "true":
        return

    # Allow CI environments
    if os.getenv("CI") or os.getenv("GITHUB_ACTIONS"):
        return

    project_root = find_project_root()
    if not project_root:
        project_root = "/path/to/arqe"  # fallback

    print("\n" + "=" * 70)
    print("❌ ERROR: Don't run pytest directly from tests/unit/db/!")
    print("")
    print("✅ CORRECT: Go to project root and use:")
    print(f"   cd {project_root} && make test-unit-db")
    print("")
    print("💡 PASS PYTEST ARGUMENTS:")
    print(f'   cd {project_root} && make test-unit-db PYTEST_ARGS="-k test_specific -v"')
    print("")
    print("💡 WHY USE MAKEFILE TARGETS?")
    print("  • Set up correct PYTHONPATH environment variables")
    print("  • Handle Docker container setup automatically")
    print("  • Use the correct virtual environment")
    print("  • Run architecture linting first")
    print("")
    print(f"📚 See all available targets: cd {project_root} && make help")
    print("=" * 70)
    sys.exit(1)


# Minimal BaseModel for class_row factory
class BaseModel:
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)


# Configure logger for this module. Pytest will capture its output.
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)  # Ensure DEBUG messages from this logger are processed

# Configuration
POSTGRES_IMAGE = "postgres:17"
CONTAINER_NAME = "pytest-postgres-db-test-async"
DB_USER = "testuser"
DB_PASSWORD = "testpassword"
DB_NAME = "testdb"
HOST_PORT = 5436
# Define DSN for use in the fixture
DB_TEST_DSN = f"dbname={DB_NAME} user={DB_USER} password={DB_PASSWORD} host=localhost port={HOST_PORT}"
DB_TEST_DSN_LOG = f"dbname={DB_NAME} user={DB_USER} password=****** host=localhost port={HOST_PORT}"

# --- Docker Fixture (Remains Synchronous for setup/teardown) ---


@pytest.fixture(scope="session", autouse=True)
def postgres_container(request):
    """
    Manages a PostgreSQL Docker container for the test session.
    Synchronous fixture as it deals with Docker setup/teardown.
    """
    client = None
    try:
        client = docker.from_env()
        client.ping()  # Quick check to verify connection
        logger.info("Successfully connected to Docker daemon.")
    except docker.errors.DockerException as e:
        pytest.fail(
            f"Failed to connect to Docker daemon: {e}\nPlease ensure Docker is running and accessible.",
            pytrace=False,
        )
    except Exception as e:
        pytest.fail(f"An unexpected error occurred while initializing Docker client: {e}", pytrace=False)

    container = None
    conn_check_sync = None
    try:
        # Remove existing container with the same name, if any
        try:
            old_container = client.containers.get(CONTAINER_NAME)
            logger.info(f"Removing existing container: {CONTAINER_NAME}")
            old_container.remove(force=True)
        except docker.errors.NotFound:
            pass  # No old container found, proceed

        logger.info(f"Starting PostgreSQL container ({POSTGRES_IMAGE}) named {CONTAINER_NAME} on port {HOST_PORT}...")
        container = client.containers.run(
            POSTGRES_IMAGE,
            name=CONTAINER_NAME,
            environment={
                "POSTGRES_USER": DB_USER,
                "POSTGRES_PASSWORD": DB_PASSWORD,
                "POSTGRES_DB": DB_NAME,
            },
            ports={"5432/tcp": HOST_PORT},
            detach=True,
            remove=False,
        )

        # Wait for PostgreSQL to be ready using synchronous connection check
        logger.info("Waiting for PostgreSQL to be ready (sync check)...")
        retries = 10
        delay = 3
        for i in range(retries):
            try:
                # Use synchronous psycopg connect for readiness check
                conn_check_sync = psycopg.connect(
                    dbname=DB_NAME,
                    user=DB_USER,
                    password=DB_PASSWORD,
                    host="localhost",
                    port=HOST_PORT,
                    connect_timeout=2,
                    row_factory=dict_row,
                )
                conn_check_sync.close()
                logger.info("PostgreSQL container is ready (sync check complete).")
                break
            except psycopg.OperationalError as e:
                if conn_check_sync:
                    conn_check_sync.close()
                sqlstate = e.diag.sqlstate if e.diag else None
                err_msg = str(e).lower()
                if (
                    sqlstate == "57P03"
                    or "connection refused" in err_msg
                    or "database system is starting up" in err_msg
                    or "server closed the connection unexpectedly" in err_msg
                ):
                    logger.info(f"Waiting... attempt {i + 1}/{retries}. Error: {str(e)} (SQLSTATE: {sqlstate})")
                    time.sleep(delay)
                    try:
                        container.reload()
                        if container.status != "running":
                            logger.error(
                                f"Container {CONTAINER_NAME} stopped unexpectedly during startup wait. "
                                f"Status: {container.status}"
                            )
                            try:
                                logs = container.logs().decode("utf-8", errors="replace")
                                logger.error(
                                    f"--- {CONTAINER_NAME} Logs (Failed during startup wait) ---\n{logs}\n"
                                    f"---------------------------------------------------"
                                )
                            except Exception as log_err:
                                logger.error(
                                    f"Failed to retrieve logs for stopped container {CONTAINER_NAME} "
                                    f"during startup: {log_err}"
                                )
                            pytest.fail(
                                f"PostgreSQL container {CONTAINER_NAME} stopped during startup check. Check logs."
                            )
                    except docker.errors.NotFound:
                        logger.error(f"Container {CONTAINER_NAME} not found during startup wait. Did it fail to start?")
                        pytest.fail(f"PostgreSQL container {CONTAINER_NAME} disappeared during startup check.")
                    except Exception as status_err:
                        logger.error(f"Error checking container status during startup wait: {status_err}")
                else:
                    sqlstate = e.diag.sqlstate if e.diag else "N/A"
                    logger.error(f"Unexpected OperationalError while waiting: {str(e)} (SQLSTATE: {sqlstate})")
                    raise
            except Exception as e:
                if conn_check_sync:
                    conn_check_sync.close()
                logger.error(f"Unexpected error while waiting for DB: {str(e)}")
                time.sleep(delay)
        else:
            logs = "(Could not retrieve logs)"
            try:
                container.reload()
                logs = container.logs().decode("utf-8", errors="replace")
            except Exception as log_err:
                logger.error(f"Failed to retrieve logs after timeout for container {CONTAINER_NAME}: {log_err}")
            logger.error(
                f"--- {CONTAINER_NAME} Logs (Timeout waiting for ready) ---\n{logs}\n"
                f"---------------------------------------------------"
            )
            pytest.fail(
                f"PostgreSQL container ({CONTAINER_NAME}) did not become ready after "
                f"{retries * delay} seconds. Check logs."
            )

        yield container

    finally:
        if conn_check_sync and not conn_check_sync.closed:
            conn_check_sync.close()
        if container:
            try:
                container.reload()
                if container.status != "running":
                    logger.warning(
                        f"Container {CONTAINER_NAME} was not running before explicit stop. Status: {container.status}"
                    )
                    try:
                        logs = container.logs().decode("utf-8", errors="replace")
                        logger.error(
                            f"--- {CONTAINER_NAME} Logs (Container stopped unexpectedly) ---\n{logs}\n"
                            f"---------------------------------------------------"
                        )
                    except Exception as log_err:
                        logger.error(f"Failed to retrieve logs for stopped container {CONTAINER_NAME}: {log_err}")
                logger.info(f"Stopping PostgreSQL container: {CONTAINER_NAME}")
                container.stop()
                logger.info(f"Removing PostgreSQL container: {CONTAINER_NAME}")
                container.remove()
                logger.info("Container stopped and removed.")
            except docker.errors.NotFound:
                logger.warning(f"Container {CONTAINER_NAME} already removed.")
            except docker.errors.APIError as e:
                logger.error(f"Error stopping/removing container {CONTAINER_NAME}: {e}")
                try:
                    logs = container.logs().decode("utf-8", errors="replace")
                    logger.error(
                        f"--- {CONTAINER_NAME} Logs (APIError during cleanup) ---\n{logs}\n"
                        f"---------------------------------------------------"
                    )
                except Exception as log_err:
                    logger.error(f"Additionally failed to retrieve logs for {CONTAINER_NAME} after APIError: {log_err}")
            except Exception as e:
                logger.error(f"Unexpected error during container cleanup {CONTAINER_NAME}: {e}")
        else:
            try:
                stale_container = client.containers.get(CONTAINER_NAME)
                logger.warning(
                    f"Attempting to remove container {CONTAINER_NAME} by name as main object reference was lost."
                )
                stale_container.remove(force=True)
                logger.info("Container removed by name.")
            except docker.errors.NotFound:
                pass
            except docker.errors.APIError as e:
                logger.error(f"Error removing container {CONTAINER_NAME} by name: {e}")


# --- Helper functions ---


def extract_function_name_from_statement(stmt_text):
    """Extract function name from CREATE FUNCTION statement."""
    import re

    # Match CREATE [OR REPLACE] FUNCTION function_name
    match = re.search(r"CREATE\s+(?:OR\s+REPLACE\s+)?FUNCTION\s+([a-zA-Z_][a-zA-Z0-9_]*)", stmt_text, re.IGNORECASE)
    return match.group(1) if match else None


def clear_error_logs():
    """Clear error logs at start of test session to avoid stale information."""
    log_dir = "tests/unit/db/logs"
    for log_file in ["failed_statement.log", "inerror_statement.log"]:
        log_path = os.path.join(log_dir, log_file)
        if os.path.exists(log_path):
            os.remove(log_path)
            logger.debug(f"Cleared stale error log: {log_path}")


# --- Helper function for statement-by-statement execution ---
async def load_sql_file_parsed_by_statement(cur, filepath, file_description):
    logger.info(f"Attempting to load {file_description} from: {filepath} (statement by statement)")
    try:
        with open(filepath, "r") as f:
            sql_content = f.read()
        if not sql_content.strip():
            if file_description == "schema":
                pytest.fail(f"{file_description.capitalize()} file {filepath} is empty.")
            else:
                logger.warning(f"{file_description.capitalize()} file {filepath} is empty or contains only whitespace.")
                return

        statements = sqlparse.split(sql_content)
        executed_count = 0
        for stmt_idx, stmt_text in enumerate(statements):
            cleaned_stmt = stmt_text.strip()
            if cleaned_stmt:
                # Extract context information for better error reporting
                func_name = extract_function_name_from_statement(cleaned_stmt)
                context_info = f"Function: {func_name}()" if func_name else f"Statement {stmt_idx + 1}"

                logger.debug(
                    f"Executing statement {stmt_idx + 1}/{len(statements)} from {file_description} file: "
                    f"{cleaned_stmt[:200]}{'...' if len(cleaned_stmt) > 200 else ''}"
                )
                try:
                    await cur.execute(cleaned_stmt)
                    if cur.connection.info.transaction_status == psycopg.pq.TransactionStatus.INERROR:
                        error_log_path_inerror = "tests/unit/db/logs/inerror_statement.log"
                        os.makedirs(os.path.dirname(error_log_path_inerror), exist_ok=True)
                        with open(error_log_path_inerror, "w") as log_file_inerror:
                            log_file_inerror.write(
                                f"Transaction entered INERROR state after executing statement from "
                                f"{file_description} file {filepath}\n"
                            )
                            log_file_inerror.write(f"Context: {context_info}\n")
                            log_file_inerror.write(f"Source file: {os.path.basename(filepath)}\n")
                            log_file_inerror.write(f"Statement ({stmt_idx + 1}/{len(statements)}): {cleaned_stmt}\n")
                        logger.error(
                            f"TRANSACTION IN ERROR STATE after executing statement {stmt_idx + 1} from "
                            f"{filepath}. See {error_log_path_inerror}"
                        )
                        pytest.fail(
                            f"TRANSACTION IN ERROR STATE after loading {file_description} "
                            f"({context_info}). See {error_log_path_inerror}."
                        )
                    executed_count += 1
                except psycopg.Error as e:
                    error_log_path = "tests/unit/db/logs/failed_statement.log"
                    os.makedirs(os.path.dirname(error_log_path), exist_ok=True)
                    with open(error_log_path, "w") as log_file:
                        log_file.write(f"Error loading {file_description} from {filepath}\n")
                        log_file.write(f"Context: {context_info}\n")
                        log_file.write(f"Source file: {os.path.basename(filepath)}\n")
                        log_file.write(f"Failed statement ({stmt_idx + 1}/{len(statements)}):\n{cleaned_stmt}\n\n")
                        log_file.write(f"PostgreSQL Error: {str(e)}\n")
                        log_file.write(f"SQLSTATE: {e.diag.sqlstate if e.diag else 'N/A'}\n")
                        log_file.write(f"Error position: {e.diag.statement_position if e.diag else 'N/A'}\n")
                        if hasattr(e.diag, "context") and e.diag.context:
                            log_file.write(f"PostgreSQL Context: {e.diag.context}\n")
                        if hasattr(e.diag, "message_detail") and e.diag.message_detail:
                            log_file.write(f"Detail: {e.diag.message_detail}\n")

                    logger.error(f"Error executing statement {stmt_idx + 1} from {filepath}: {str(e)}")
                    logger.error(f"Failed SQL ({context_info}):\n{cleaned_stmt}")
                    logger.error(f"SQLSTATE: {e.diag.sqlstate if e.diag else 'N/A'}. See {error_log_path} for details.")
                    current_fail_message = (
                        f"Failed to load {file_description} ({context_info}). PostgreSQL Error: {str(e)}"
                    )
                    pytest.fail(current_fail_message)
                except Exception as e:
                    logger.error(f"Unexpected Python error on statement {stmt_idx + 1} from {filepath}: {str(e)}")
                    logger.error(f"Failed SQL ({context_info}):\n{cleaned_stmt}")
                    current_fail_message = (
                        f"Unexpected Python error during {file_description} loading ({context_info})."
                    )
                    pytest.fail(current_fail_message)
        logger.info(
            f"{file_description.capitalize()} loaded successfully "
            f"({executed_count} non-empty statements executed) from {filepath}."
        )
    except FileNotFoundError:
        pytest.fail(
            f"{file_description.capitalize()} file not found at {filepath}. "
            f"Run 'make generated-db-files' or specific make target first."
        )
    except Exception as e:
        pytest.fail(f"Unexpected error preparing to load {file_description} from {filepath}: {str(e)}")


# --- Session-Scoped Database Setup ---
@pytest_asyncio.fixture(scope="session")
async def _db_main_setup_async(postgres_container):  # Depends on the container being ready
    """
    Connects to the database once per session and loads schema and functions.
    This fixture ensures setup is done before any test relying on db_conn_async runs.
    """
    logger.info("Performing one-time database schema and functions setup (session-scoped)...")

    # Clear any stale error logs from previous test runs
    clear_error_logs()

    conn_dsn = DB_TEST_DSN

    base_dir = os.path.dirname(__file__)  # tests/unit/db
    schema_path = os.path.abspath(os.path.join(base_dir, "../../../db/generated/schema.sql"))
    funcs_path = os.path.abspath(os.path.join(base_dir, "../../../db/generated/funcs.sql"))

    if not os.path.exists(schema_path):
        pytest.fail(f"Schema file not found during session setup: {schema_path}")
    if not os.path.exists(funcs_path):
        pytest.fail(f"Functions file not found during session setup: {funcs_path}")

    async_conn_for_setup = None
    try:
        # autocommit=False allows load_sql_file_parsed_by_statement to manage
        # its own partial commits/rollbacks if necessary
        async_conn_for_setup = await psycopg.AsyncConnection.connect(conn_dsn, autocommit=False)
        async with async_conn_for_setup.cursor(row_factory=dict_row) as cur:  # Using dict_row for setup simplicity
            logger.info(f"Session Setup: Loading schema from: {schema_path}")
            await load_sql_file_parsed_by_statement(cur, schema_path, "schema")
            logger.info(f"Session Setup: Loading functions from: {funcs_path}")
            await load_sql_file_parsed_by_statement(cur, funcs_path, "functions")
            await async_conn_for_setup.commit()  # Commit all schema and function changes
        logger.info("Database schema and functions loaded successfully (session-scoped).")
    except psycopg.Error as e:
        if async_conn_for_setup and not async_conn_for_setup.closed:
            try:
                await async_conn_for_setup.rollback()  # Attempt to rollback on error during setup
            except Exception as rb_ex:
                logger.error(f"Error during rollback in session setup: {rb_ex}")
        logger.error(f"Error during session-scoped DB setup: {e}\n{traceback.format_exc()}")
        pytest.fail(f"Failed to set up database schema/functions for the session: {e}")
    finally:
        if async_conn_for_setup and not async_conn_for_setup.closed:
            await async_conn_for_setup.close()


# --- Async Database Connection Fixture (Function-Scoped with Transaction Isolation) ---
@pytest_asyncio.fixture(scope="function")
async def db_conn_async(request, _db_main_setup_async):  # Depends on _db_main_setup_async
    """
    Provides an isolated asynchronous database connection for each test function.
    Schema and functions are pre-loaded once per session by _db_main_setup_async.
    Each test runs within its own transaction, which is rolled back afterwards.
    """
    logger.debug(f"Creating new async DB connection for test: {request.node.name} using DSN: {DB_TEST_DSN_LOG}")
    async_conn = None

    try:
        # Connect using the DSN, autocommit must be False to manage transactions
        async_conn = await psycopg.AsyncConnection.connect(DB_TEST_DSN, autocommit=False)
        logger.debug(f"db_conn_async: async_conn object after connect is of type: {type(async_conn)}")

        conn_pid_for_log = "<unknown>"
        try:
            if async_conn and hasattr(async_conn, "info") and async_conn.info:
                conn_pid_for_log = async_conn.info.backend_pid
            logger.debug(f"Async DB connection established for {request.node.name}: PID {conn_pid_for_log}")
        except AttributeError as e_info:
            logger.error(
                f"db_conn_async: AttributeError for {request.node.name} accessing info: {e_info}",
                exc_info=True,
            )

        # Correctly use the transaction as an async context manager
        async with (
            async_conn.transaction() as actual_transaction_obj
        ):  # actual_transaction_obj is psycopg.AsyncTransaction
            logger.debug(f"Transaction started for test: {request.node.name} on connection PID {conn_pid_for_log}")

            try:
                yield async_conn  # Provide the connection to the test, test runs within this transaction
            finally:
                # This 'finally' ensures rollback happens before 'async with actual_transaction_obj' exits.
                # If the test (yield) succeeded, this forces rollback instead of the default commit.
                # If test fails, actual_transaction_obj.__aexit__ (called by 'async with')
                # would also attempt rollback.
                logger.debug(f"Setting force_rollback=True for test: {request.node.name} (PID {conn_pid_for_log})")
                actual_transaction_obj.force_rollback = True
                # No explicit rollback call needed here; __aexit__ will handle it based on force_rollback.

        # logger.debug(f"Transaction block exited for {request.node.name}") # Handled by 'async with'

    except psycopg.Error as e:
        # Log with exc_info=True for full traceback, and ensure PID is safely accessed
        pid_for_err_log = "<unknown>"
        if async_conn and hasattr(async_conn, "info") and async_conn.info:  # Safe access
            pid_for_err_log = async_conn.info.backend_pid
        logger.error(
            (
                f"psycopg.Error for {request.node.name} (PID {pid_for_err_log}): {e}\n"
                f"SQLSTATE: {e.diag.sqlstate if e.diag else 'N/A'}"
            ),
            exc_info=True,
        )
        # No need to manually rollback 'tx' here as it was not correctly initialized or 'async with' handles it.
        pytest.fail(f"Failed to provide DB connection or test failed for {request.node.name}: {e}")
    except Exception as e_gen:  # Catch other potential errors
        pid_for_err_log = "<unknown>"
        if async_conn and hasattr(async_conn, "info") and async_conn.info:  # Safe access
            pid_for_err_log = async_conn.info.backend_pid
        logger.error(
            f"Generic error during db_conn_async for {request.node.name} (PID {pid_for_err_log}): {e_gen}",
            exc_info=True,
        )
        pytest.fail(f"Generic failure in db_conn_async for {request.node.name}: {e_gen}")
    finally:
        # This 'finally' is for the outer 'try' block, ensuring connection closure.
        if async_conn:
            # Safely access PID for logging, connection might be in a weird state
            pid_for_close_log = "<unknown>"
            try:
                if async_conn.info and async_conn.info.backend_pid:
                    pid_for_close_log = async_conn.info.backend_pid
            except Exception:  # Catch any issue accessing info on a potentially broken conn
                pass  # pid_for_close_log remains "<unknown>"
            logger.debug(f"Closing async DB connection for test: {request.node.name} (PID {pid_for_close_log})")
            await async_conn.close()
            logger.debug(f"Async DB connection closed for test: {request.node.name}")


@pytest_asyncio.fixture(scope="function")
async def db_cursor_async(db_conn_async):  # db_conn_async IS the connection object
    """Provides an asynchronous cursor from the db_conn_async fixture."""
    actual_conn = db_conn_async  # Use the connection object directly
    pid_str = actual_conn.info.backend_pid if actual_conn and actual_conn.info else "UNKNOWN"
    logger.debug(f"Creating std cursor from actual_conn (PID {pid_str})")
    async with actual_conn.cursor() as cur:
        yield cur


@pytest_asyncio.fixture(scope="function")
async def db_hybrid_cursor_async(db_conn_async):  # db_conn_async IS the connection object
    """
    Provides an asynchronous cursor with a hybrid row factory, using the
    test-isolated connection from db_conn_async.
    """
    actual_conn = db_conn_async  # Use the connection object directly
    pid_str = actual_conn.info.backend_pid if actual_conn and actual_conn.info else "UNKNOWN"
    logger.debug(f"Creating hybrid cursor from actual_conn (PID {pid_str})")
    async with actual_conn.cursor(row_factory=hybrid_row_factory(BaseModel)) as cur:
        yield cur
