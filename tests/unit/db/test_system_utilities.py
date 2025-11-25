"""
Unit tests for system utility functions like health checks and diagnostics.
"""

import logging

import pytest

from packages.db_api.db_api import dbapi

logger = logging.getLogger(__name__)


class TestSystemUtilities:
    """Test system utility functions for health checks and diagnostics."""

    @pytest.mark.asyncio
    async def test_db_health_check(self, db_conn_async):
        """Test that db_health_check returns 1 for successful connection."""
        result = await dbapi.db_health_check(db_conn_async)

        assert result == 1, "Health check should return 1 for successful connection"
        assert isinstance(result, int), "Health check should return an integer"

    @pytest.mark.asyncio
    async def test_db_get_version(self, db_conn_async):
        """Test that db_get_version returns PostgreSQL version string."""
        version = await dbapi.db_get_version(db_conn_async)

        assert version is not None, "Version should not be None"
        assert isinstance(version, str), "Version should be a string"
        assert len(version) > 0, "Version string should not be empty"

        # Basic sanity check that it looks like a PostgreSQL version
        # PostgreSQL versions typically contain numbers and dots
        assert any(char.isdigit() for char in version), "Version should contain digits"

        logger.debug(f"Database version: {version}")

    @pytest.mark.asyncio
    async def test_health_check_multiple_calls(self, db_conn_async):
        """Test that health check is consistent across multiple calls."""
        results = []
        for _ in range(3):
            result = await dbapi.db_health_check(db_conn_async)
            results.append(result)

        # All results should be 1
        assert all(r == 1 for r in results), "All health checks should return 1"
        assert len(set(results)) == 1, "All health check results should be identical"
