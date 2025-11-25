import logging

import psycopg  # Use psycopg v3
import pytest

# Configure logger for this module. Pytest will capture its output.
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)  # Ensure DEBUG messages from this logger are processed

# These tests rely on the fixtures defined in conftest.py
# Uses the ASYNC fixtures now


@pytest.mark.asyncio
async def test_database_connection(db_conn_async):  # Parameter name reverted
    actual_conn = db_conn_async  # db_conn_async IS the connection object from the fixture
    logger.debug(
        f"test_database_connection: using actual_conn (from db_conn_async fixture) of type {type(actual_conn)}"
    )
    assert actual_conn is not None, "actual_conn (from db_conn_async) should be provided"

    try:
        assert not actual_conn.closed, "Async database connection should be open"

        async with actual_conn.cursor() as cur:
            logger.debug(f"test_database_connection: cur is of type {type(cur)}")
            await cur.execute("SELECT 1 AS value;")
            result = await cur.fetchone()
            assert result[0] == 1, "Simple query should return 1"
        logger.info("Async connection test successful.")

    except psycopg.Error as e:
        logger.error(
            f"psycopg.Error in test_database_connection: {e} (SQLSTATE: {e.diag.sqlstate if e.diag else 'N/A'})",
            exc_info=True,
        )
        pytest.fail(f"Async database connection test failed due to psycopg.Error: {e}")
    except Exception as e_gen:
        logger.error(f"Generic error in test_database_connection: {e_gen}", exc_info=True)
        pytest.fail(f"Async database connection test failed due to generic error: {e_gen}")


@pytest.mark.asyncio
async def test_database_cursor(db_cursor_async):  # Parameter name reverted
    actual_cursor = db_cursor_async  # db_cursor_async IS the cursor object from the fixture
    logger.debug(
        f"test_database_cursor: using actual_cursor (from db_cursor_async fixture) of type {type(actual_cursor)}"
    )
    assert actual_cursor is not None, "actual_cursor (from db_cursor_async) should be provided"

    try:
        assert not actual_cursor.closed, "Async database cursor should be open"
        await actual_cursor.execute("SELECT current_database() AS db_name;")
        result = await actual_cursor.fetchone()
        assert isinstance(result[0], str), "Query should return DB name as string"
        logger.info(f"Async cursor test successful, connected to database: {result[0]}")

    except psycopg.Error as e:
        logger.error(
            f"psycopg.Error in test_database_cursor: {e} (SQLSTATE: {e.diag.sqlstate if e.diag else 'N/A'})",
            exc_info=True,
        )
        pytest.fail(f"Async database cursor test failed due to psycopg.Error: {e}")
    except Exception as e_gen:
        logger.error(f"Generic error in test_database_cursor: {e_gen}", exc_info=True)
        pytest.fail(f"Async database cursor test failed due to generic error: {e_gen}")


@pytest.mark.asyncio
async def test_schema_loaded(db_cursor_async):  # Parameter name reverted
    actual_cursor = db_cursor_async  # db_cursor_async IS the cursor object from the fixture
    logger.debug(
        f"test_schema_loaded: using actual_cursor (from db_cursor_async fixture) of type {type(actual_cursor)}"
    )
    table_name_to_check = "users"
    assert actual_cursor is not None, "actual_cursor (from db_cursor_async) should be provided"

    try:
        assert not actual_cursor.closed, "Async database cursor should be open"
        await actual_cursor.execute(
            "SELECT 1 AS found FROM information_schema.tables WHERE table_schema = 'public' AND table_name = %s;",
            (table_name_to_check,),
        )
        result = await actual_cursor.fetchone()
        assert result is not None and result[0] == 1, f"Table '{table_name_to_check}' not found."
        logger.info(f"Async schema loading check successful (found table '{table_name_to_check}').")

    except psycopg.Error as e:
        logger.error(
            f"psycopg.Error in test_schema_loaded: {e} (SQLSTATE: {e.diag.sqlstate if e.diag else 'N/A'})",
            exc_info=True,
        )
        pytest.fail(f"Async schema check failed due to psycopg.Error: {e}")
    except Exception as e_gen:
        logger.error(f"Generic error in test_schema_loaded: {e_gen}", exc_info=True)
        pytest.fail(f"Async schema check test failed due to generic error: {e_gen}")


# You can now start adding tests for your actual db_api functions
# Example:
# from packages.db_api.db_api import dbapi # Adjust import path if needed
#
# def test_create_user(db_cursor):
#     # Assumes you have a create_user function in dbapi and a corresponding SQL function
#     try:
#         user_id = dbapi.create_user(db_cursor, name="Test User", email="test@example.com")
#         assert isinstance(user_id, int) # Or whatever type your function returns
#
#         # Verify the user was created (optional but good practice)
#         db_cursor.execute("SELECT name, email FROM users WHERE id = %s;", (user_id,))
#         user_data = db_cursor.fetchone()
#         assert user_data == ("Test User", "test@example.com")
#         logger.info(f"Successfully created and verified user with ID: {user_id}")
#
#     except psycopg.Error as e:
#         pytest.fail(f"Test test_create_user failed: {e} (SQLSTATE: {e.diag.sqlstate if e.diag else 'N/A'})")
#     except AttributeError:
#          pytest.fail("Failed test_create_user: Ensure 'create_user' exists in the imported 'dbapi' module.")
#     # Remember the db_cursor fixture handles rollback, so the user won't persist.
