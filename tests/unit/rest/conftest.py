"""
Lightweight fixtures for REST unit tests.

The minimal SaaS template currently has a single REST unit test module that
focuses on the Clerk service. These helpers keep the test setup simple while
still providing common patterns we may expand on as the template grows.
"""

import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio


@pytest_asyncio.fixture
async def mock_db_conn():
    """Return an async context manager that mimics a database connection."""
    mock_conn = AsyncMock()
    mock_conn.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_conn.__aexit__ = AsyncMock(return_value=None)
    return mock_conn


@pytest.fixture
def mock_user_factory():
    """Generate simple user-like objects for tests that need identity data."""

    def create(clerk_id: str | None = None, email: str | None = None) -> SimpleNamespace:
        now = datetime.now(timezone.utc)
        return SimpleNamespace(
            id=uuid.uuid4(),
            clerk_id=clerk_id or f"test-user-{uuid.uuid4().hex[:8]}",
            email=email or f"test-{uuid.uuid4().hex[:8]}@example.com",
            first_name="Test",
            last_name="User",
            created_at=now,
            updated_at=now,
        )

    return create


