# tests/system/conftest.py
# Shared fixtures for all system tests (e.g., database setup)

import asyncio
import os

# Add project root to Python path for imports
import sys
import uuid
from pathlib import Path

import psycopg  # For connecting and executing SQL
import pytest
from testcontainers.core.network import Network
from testcontainers.postgres import PostgresContainer

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))


# Define paths to SQL files - relative to project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent  # Adjusted to be correct from tests/system/
SCHEMA_SQL_PATH = PROJECT_ROOT / "db" / "generated" / "schema.sql"
FUNCS_SQL_PATH = PROJECT_ROOT / "db" / "generated" / "funcs.sql"


@pytest.fixture(scope="session")
def generated_sql_files_exist():
    """Fixture to ensure schema.sql and funcs.sql exist."""
    if not SCHEMA_SQL_PATH.exists() or not FUNCS_SQL_PATH.exists():
        pytest.fail(
            f"db/generated/schema.sql (exists: {SCHEMA_SQL_PATH.exists()}) or "
            f"db/generated/funcs.sql (exists: {FUNCS_SQL_PATH.exists()}) not found. "
            "Run 'make schema funcs' first."
        )
    return True


@pytest.fixture(scope="session")
def system_test_network():
    """Session-scoped fixture for a shared Docker network."""
    with Network() as network:
        yield network


@pytest.fixture(scope="session")
def postgres_container_instance(generated_sql_files_exist, system_test_network: Network):
    """Session-scoped PostgreSQL container instance."""
    postgres_alias = "test-db-alias"
    with (
        PostgresContainer("postgres:17").with_network(system_test_network).with_network_aliases(postgres_alias)
    ) as postgres_container:
        host_ip = postgres_container.get_container_host_ip()
        exposed_port = postgres_container.get_exposed_port(5432)
        dsn_for_direct_connection = (
            f"postgresql://{postgres_container.username}:{postgres_container.password}@"
            f"{host_ip}:{exposed_port}/{postgres_container.dbname}"
        )

        try:
            with psycopg.connect(dsn_for_direct_connection) as conn:
                with conn.cursor() as cur:
                    print(f"Applying schema from {SCHEMA_SQL_PATH}...")
                    cur.execute(SCHEMA_SQL_PATH.read_text())
                    print(f"Applying functions from {FUNCS_SQL_PATH}...")
                    cur.execute(FUNCS_SQL_PATH.read_text())
                conn.commit()
            print("Schema and functions applied successfully to test PostgreSQL container.")

            # Seed basic test data for system tests
            print("Seeding basic test data for system tests...")
            asyncio.run(_seed_system_test_data(dsn_for_direct_connection))
            print("Basic test data seeded successfully.")
        except Exception as e:
            pytest.fail(
                f"Failed to connect to test PostgreSQL or apply schema/funcs: {e} (DSN: {dsn_for_direct_connection})"
            )

        yield postgres_container


@pytest.fixture(scope="session")
def postgres_db(postgres_container_instance):
    """Database connection string for Docker containers."""
    postgres_container = postgres_container_instance
    postgres_alias = "test-db-alias"
    dsn_for_api_container = (
        f"postgresql://{postgres_container.username}:{postgres_container.password}@"
        f"{postgres_alias}:5432/{postgres_container.dbname}"
    )
    print(f"Yielding DATABASE_URL for API container: {dsn_for_api_container}")
    return dsn_for_api_container


@pytest.fixture(scope="session")
def postgres_db_host(postgres_container_instance):
    """Database connection string for host access (from test code)."""
    postgres_container = postgres_container_instance
    host_ip = postgres_container.get_container_host_ip()
    exposed_port = postgres_container.get_exposed_port(5432)
    dsn_for_host_connection = (
        f"postgresql://{postgres_container.username}:{postgres_container.password}@"
        f"{host_ip}:{exposed_port}/{postgres_container.dbname}"
    )
    print(f"Yielding DATABASE_URL for host access: {dsn_for_host_connection}")
    return dsn_for_host_connection


async def _seed_system_test_data(dsn: str):
    """
    Seed basic test data required for system tests.
    Creates test users.
    """
    async with await psycopg.AsyncConnection.connect(dsn) as conn:
        async with conn.transaction():
            # Create an admin user using raw SQL to avoid mapping issues
            admin_user_id = uuid.uuid4()
            admin_clerk_id = f"test_admin_{uuid.uuid4().hex[:8]}"
            admin_email = f"admin_{uuid.uuid4().hex[:8]}@example.com"

            await conn.execute(
                """
                INSERT INTO users (id, clerk_id, email, first_name, last_name, email_verified)
                VALUES (%s, %s, %s, %s, %s, %s)
            """,
                (admin_user_id, admin_clerk_id, admin_email, "Test", "Admin", True),
            )

            # Create a second test user
            test_user_id = uuid.uuid4()
            test_clerk_id = f"test_user_{uuid.uuid4().hex[:8]}"
            test_email = f"testuser_{uuid.uuid4().hex[:8]}@example.com"

            await conn.execute(
                """
                INSERT INTO users (id, clerk_id, email, first_name, last_name, email_verified)
                VALUES (%s, %s, %s, %s, %s, %s)
            """,
                (test_user_id, test_clerk_id, test_email, "Test", "User", True),
            )

            print(f"Created admin user {admin_email} and test user {test_email}")


import pytest


class _ForceRollbackForTest(Exception):
    """Custom exception to force a transaction rollback in tests."""

    pass


@pytest.fixture(scope="function")
async def db_conn_async(postgres_db_host):
    """
    Provides an async database connection for tests. Each test runs within a
    transaction that is *always* rolled back, ensuring test isolation.
    This is achieved by raising a specific exception after the test yields,
    triggering the transaction context manager's rollback-on-exception behavior,
    and then catching that specific exception so the test itself doesn't fail.
    """
    conn = await psycopg.AsyncConnection.connect(postgres_db_host)
    try:
        async with conn.transaction():  # Handles begin and commit/rollback via __aenter__/__aexit__
            yield conn  # Test code runs here
            # After the test code finishes, raise our specific exception
            # to force the 'conn.transaction()' context manager to roll back.
            raise _ForceRollbackForTest()
    except _ForceRollbackForTest:
        # This exception is expected and is used to ensure rollback.
        # Suppress it so the test doesn't report an error.
        pass
    finally:
        # Ensure the connection is closed regardless of what happened.
        if conn and not conn.closed:
            await conn.close()
