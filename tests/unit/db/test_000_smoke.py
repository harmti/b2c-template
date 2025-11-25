"""
Smoke tests for database functionality.

These tests run first (test_000_) to catch fundamental SQL issues early
before running the full test suite. If these fail, it likely indicates
a basic schema or function problem that would cause many tests to fail.
"""

import pytest


@pytest.mark.asyncio
async def test_basic_database_connectivity(db_conn_async):
    """Test basic database connectivity and simple query execution."""
    async with db_conn_async.cursor() as cur:
        await cur.execute("SELECT 1 as test_value")
        result = await cur.fetchone()
        assert result[0] == 1


@pytest.mark.asyncio
async def test_core_tables_exist(db_conn_async):
    """Test that core tables exist and are accessible."""
    async with db_conn_async.cursor() as cur:
        # Test core tables exist
        core_tables = ["users", "audit_log"]

        for table in core_tables:
            await cur.execute(
                """
                SELECT EXISTS (
                    SELECT FROM information_schema.tables
                    WHERE table_name = %s
                )
            """,
                (table,),
            )
            exists = await cur.fetchone()
            assert exists[0], f"Core table '{table}' does not exist"


@pytest.mark.asyncio
async def test_basic_function_execution(db_conn_async):
    """Test that basic database functions can be called without syntax errors."""
    async with db_conn_async.cursor() as cur:
        # Test a simple function that should always work
        await cur.execute("SELECT get_user_by_clerk_id(%s)", ("nonexistent_user_id",))
        result = await cur.fetchone()
        # Should return an empty tuple or None for non-existent user, but should not have SQL syntax errors
        # The function returns a composite type that shows as '(,,,,,,,,,)' when empty
        assert result is not None  # Query executed without error


@pytest.mark.asyncio
async def test_user_creation_flow(db_conn_async):
    """Test basic user creation to validate core functionality."""
    import uuid

    async with db_conn_async.cursor() as cur:
        # This tests the core user creation function
        test_clerk_id = f"test_user_{uuid.uuid4()}"

        await cur.execute(
            """
            SELECT create_user(%s, %s, %s, %s, %s)
        """,
            (test_clerk_id, "test@example.com", True, "Test User", "UTC"),
        )

        result = await cur.fetchone()
        user = result[0]

        assert user is not None
        # Basic validation that user creation succeeded
        # The function returns a composite type that shows as a string representation
        assert user.startswith("(")  # Should return a user record as string
