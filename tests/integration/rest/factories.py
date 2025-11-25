"""
Contains factory classes for creating test data entities.
"""

import uuid
from psycopg import AsyncConnection

from db_api.dbapi import User as DbUser
from tests.integration.rest.utils import create_db_user


class UserFactory:
    """Factory for creating DbUser instances for testing."""

    def __init__(self, conn: AsyncConnection):
        self._conn = conn

    async def create(
        self, clerk_id_prefix: str = "testclerk", email_domain: str = "example.com", **overrides
    ) -> DbUser:
        """Creates a new user with sensible defaults, allowing overrides."""
        unique_part = uuid.uuid4().hex[:8]
        defaults = {
            "clerk_id": f"{clerk_id_prefix}-{unique_part}",
            "email": f"{clerk_id_prefix}-{unique_part}@{email_domain}",
            "first_name": "Test",
            "last_name": "User",
            "email_verified": True,
        }
        defaults.update(overrides)
        user = await create_db_user(self._conn, **defaults)  # type: ignore
        if not user:
            raise ValueError("Failed to create user in UserFactory")
        return user
