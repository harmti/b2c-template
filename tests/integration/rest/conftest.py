"""
Integration test configuration for the REST API.

This conftest provides fixtures for the multi-tenant SaaS template:
database setup, FastAPI test client, and simple Clerk mocking helpers.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator, Optional

import docker
import httpx
import psycopg
import pytest
import pytest_asyncio
from docker.errors import DockerException, NotFound
from fastapi import HTTPException, status
from httpx import ASGITransport
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

# ---------------------------------------------------------------------------
# Environment & import setup
# ---------------------------------------------------------------------------
os.environ.setdefault("TESTING", "true")
os.environ.setdefault("CLERK_SECRET_KEY", "sk_test_fake")
os.environ.setdefault("CLERK_WEBHOOK_SIGNING_SECRET", "whsec_dGVzdF9zZWNyZXQ=")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
REST_ROOT = PROJECT_ROOT / "rest"
DB_API_ROOT = PROJECT_ROOT / "packages" / "db_api"

for path in (PROJECT_ROOT, REST_ROOT, DB_API_ROOT):
    str_path = str(path)
    if str_path not in sys.path:
        sys.path.insert(0, str_path)

from app import config  # noqa: E402
from app.dependencies.auth import get_current_active_user  # noqa: E402
from app.dependencies.db import get_db_connection, get_standalone_db_connection  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from db_api.dbapi import User as DbUser  # noqa: E402
from tests.integration.rest.factories import (  # noqa: E402
    UserFactory,
)


# ---------------------------------------------------------------------------
# Safety: prevent running pytest directly from this directory
# ---------------------------------------------------------------------------
def _find_project_root() -> str:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "Makefile").exists():
            return str(parent)
    return str(PROJECT_ROOT)


def pytest_configure(config):  # noqa: ARG001
    if os.getenv("MAKEFILE_RUNNING") == "true":
        return
    if os.getenv("CI") or os.getenv("GITHUB_ACTIONS"):
        return

    project_root = _find_project_root()
    banner = "=" * 70
    print(f"\n{banner}")
    print("❌ ERROR: Don't run pytest directly from tests/integration/rest/")
    print("")
    print("✅ Run from project root instead:")
    print(f"   cd {project_root} && make test-integration-rest")
    print("")
    print("💡 Pass extra args:")
    print(f'   cd {project_root} && make test-integration-rest PYTEST_ARGS="-k test_name -v"')
    print("")
    print("💡 Why Makefile?")
    print("  • Ensures env vars and PYTHONPATH are correct")
    print("  • Starts the test database container")
    print("  • Runs architecture linting first")
    print("  • Uses the right virtualenv")
    print("")
    print(f"📚 See more: cd {project_root} && make help")
    print(banner)
    sys.exit(1)


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# PostgreSQL container management
# ---------------------------------------------------------------------------
POSTGRES_IMAGE = os.getenv("TEST_POSTGRES_IMAGE", "postgres:17")
CONTAINER_NAME = os.getenv("TEST_POSTGRES_CONTAINER", "saas-template-rest-tests")
DB_USER = "testuser"
DB_PASSWORD = "testpassword"
DB_NAME = "testdb"
HOST_PORT = int(os.getenv("TEST_POSTGRES_PORT", "5437"))


def _load_database_schema() -> None:
    schema_path = PROJECT_ROOT / "db" / "generated" / "schema.sql"
    funcs_path = PROJECT_ROOT / "db" / "generated" / "funcs.sql"

    conn = psycopg.connect(
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        host="localhost",
        port=HOST_PORT,
    )
    try:
        with conn.cursor() as cur:
            with schema_path.open("r") as schema_file:
                schema_sql = schema_file.read().strip()
                if not schema_sql:
                    raise RuntimeError(f"{schema_path} is empty")
                cur.execute(schema_sql)

            with funcs_path.open("r") as funcs_file:
                funcs_sql = funcs_file.read().strip()
                if funcs_sql:
                    cur.execute(funcs_sql)

        conn.commit()
        logger.info("Loaded database schema for integration tests.")
    finally:
        conn.close()


@pytest.fixture(scope="session", autouse=True)
def postgres_container():
    try:
        docker_client = docker.from_env()
        docker_client.ping()
    except DockerException as exc:
        pytest.fail(f"Docker daemon not reachable: {exc}", pytrace=False)
    except Exception as exc:
        pytest.fail(f"Unexpected error initialising Docker client: {exc}", pytrace=False)

    container = None
    try:
        try:
            old_container = docker_client.containers.get(CONTAINER_NAME)
            logger.info("Removing previous test container %s", CONTAINER_NAME)
            old_container.remove(force=True)
        except NotFound:
            pass

        logger.info(
            "Starting PostgreSQL test container (%s) as %s on host port %s",
            POSTGRES_IMAGE,
            CONTAINER_NAME,
            HOST_PORT,
        )
        container = docker_client.containers.run(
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

        # Wait for database to become ready
        retries = 15
        delay = 2
        for attempt in range(retries):
            try:
                conn = psycopg.connect(
                    dbname=DB_NAME,
                    user=DB_USER,
                    password=DB_PASSWORD,
                    host="localhost",
                    port=HOST_PORT,
                    connect_timeout=3,
                    row_factory=dict_row,
                )
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
                conn.close()
                break
            except psycopg.OperationalError as exc:
                logger.info("Waiting for PostgreSQL (%s/%s): %s", attempt + 1, retries, exc)
                time.sleep(delay)
        else:
            pytest.fail("PostgreSQL container did not become ready in time.")

        _load_database_schema()
        yield container
    finally:
        if container is not None:
            try:
                container.stop()
                container.remove()
            except Exception as exc:
                logger.warning("Failed to clean up PostgreSQL container: %s", exc)


# ---------------------------------------------------------------------------
# Database connection pooling
# ---------------------------------------------------------------------------
async def _check_conn(conn: AsyncConnection) -> bool:
    try:
        await conn.execute("SELECT 1")
        return True
    except Exception:
        return False


@pytest_asyncio.fixture(scope="session")
async def db_pool(postgres_container) -> AsyncConnectionPool:  # noqa: ARG001
    database_url = f"postgresql://{DB_USER}:{DB_PASSWORD}@localhost:{HOST_PORT}/{DB_NAME}"

    pool = AsyncConnectionPool(
        conninfo=database_url,
        min_size=2,
        max_size=10,
        timeout=60,
        open=False,
        check=_check_conn,
    )

    try:
        await pool.open(wait=True)
    except Exception as exc:  # pragma: no cover - catastrophic failure
        await pool.close()
        pytest.fail(f"Failed to open async connection pool: {exc}")

    yield pool
    await pool.close()


# ---------------------------------------------------------------------------
# FastAPI test client with dependency overrides
# ---------------------------------------------------------------------------
@pytest_asyncio.fixture
async def app_test_client(db_pool: AsyncConnectionPool, monkeypatch) -> AsyncGenerator[httpx.AsyncClient, None]:
    test_db_url = f"postgresql://{DB_USER}:{DB_PASSWORD}@localhost:{HOST_PORT}/{DB_NAME}"
    original_db_url = config.settings.DATABASE_URL

    monkeypatch.setattr(config.settings, "DATABASE_URL", test_db_url)
    monkeypatch.setattr(config.settings, "MOCK_CLERK_AUTH", True)
    monkeypatch.setattr(config.settings, "CLERK_WEBHOOK_SIGNING_SECRET", "whsec_dGVzdF9zZWNyZXQ=")

    async def connection_override() -> AsyncGenerator[AsyncConnection, None]:
        async with db_pool.connection() as conn:
            yield conn

    fastapi_app.dependency_overrides[get_db_connection] = connection_override

    @asynccontextmanager
    async def _standalone_conn():
        conn = await psycopg.AsyncConnection.connect(test_db_url)
        try:
            yield conn
        finally:
            await conn.close()

    async def standalone_override():
        return _standalone_conn()

    fastapi_app.dependency_overrides[get_standalone_db_connection] = standalone_override

    transport = ASGITransport(app=fastapi_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client

    fastapi_app.dependency_overrides.pop(get_db_connection, None)
    fastapi_app.dependency_overrides.pop(get_standalone_db_connection, None)
    monkeypatch.setattr(config.settings, "DATABASE_URL", original_db_url)


# ---------------------------------------------------------------------------
# Authentication override helper
# ---------------------------------------------------------------------------
@pytest_asyncio.fixture
async def mock_clerk_auth(app_test_client: httpx.AsyncClient):
    current_user: Optional[DbUser] = None

    async def override_current_user() -> DbUser:
        if current_user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
        return current_user

    original_override = fastapi_app.dependency_overrides.get(get_current_active_user)
    fastapi_app.dependency_overrides[get_current_active_user] = override_current_user

    def set_user(user: Optional[DbUser]):
        nonlocal current_user
        current_user = user

    try:
        yield set_user
    finally:
        if original_override is not None:
            fastapi_app.dependency_overrides[get_current_active_user] = original_override
        else:
            fastapi_app.dependency_overrides.pop(get_current_active_user, None)


# ---------------------------------------------------------------------------
# Database helpers & factories
# ---------------------------------------------------------------------------
async def _clear_tables(conn: AsyncConnection) -> None:
    """Clear all tables for B2C template tests."""
    tables = [
        "audit_log",
        "users",
    ]
    for table in tables:
        await conn.execute(f"TRUNCATE TABLE {table} RESTART IDENTITY CASCADE;")


@pytest_asyncio.fixture
async def db_session_context(db_pool: AsyncConnectionPool) -> AsyncGenerator[AsyncConnection, None]:
    async with db_pool.connection() as conn:
        # Ensure we're not in a transaction before setting autocommit
        if conn.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
            await conn.rollback()
        await conn.set_autocommit(True)
        await _clear_tables(conn)
        yield conn


@pytest.fixture
def user_factory(db_session_context: AsyncConnection) -> UserFactory:
    return UserFactory(db_session_context)
