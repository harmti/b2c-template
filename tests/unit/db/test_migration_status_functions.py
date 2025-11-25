"""
Unit tests for migration status helper functions.

Tests the SQL functions that track baseline migration versions and determine
which migrations are pending.
"""

import logging

import pytest
import pytest_asyncio

from packages.db_api.db_api import dbapi

logger = logging.getLogger(__name__)


class TestMigrationStatusFunctions:
    """Test migration status SQL helper functions."""

    @pytest_asyncio.fixture(autouse=True)
    async def setup_baseline_marker(self, db_conn_async):
        """Set up a baseline marker for testing."""
        async with db_conn_async.transaction():
            # Insert a test baseline marker
            await db_conn_async.execute("""
                INSERT INTO schema_migrations (version, description, applied_at)
                VALUES ('000_SCHEMA_BASELINE', '002_test_migration', NOW())
                ON CONFLICT (version) DO UPDATE SET description = EXCLUDED.description
            """)
        yield
        # Cleanup
        async with db_conn_async.transaction():
            await db_conn_async.execute("""
                DELETE FROM schema_migrations WHERE version = '000_SCHEMA_BASELINE'
            """)

    @pytest.mark.asyncio
    async def test_get_baseline_version(self, db_conn_async):
        """Test get_baseline_version() returns the correct baseline."""
        result = await dbapi.get_baseline_version(db_conn_async)

        assert result is not None, "Baseline version should not be None"
        assert result == "002_test_migration", f"Expected '002_test_migration', got '{result}'"
        logger.debug(f"Baseline version: {result}")

    @pytest.mark.asyncio
    async def test_get_baseline_version_no_baseline(self, db_conn_async):
        """Test get_baseline_version() returns NULL when no baseline exists."""
        # Remove the baseline marker
        async with db_conn_async.transaction():
            await db_conn_async.execute("DELETE FROM schema_migrations WHERE version = '000_SCHEMA_BASELINE'")

        result = await dbapi.get_baseline_version(db_conn_async)

        assert result is None, "Should return NULL when no baseline exists"

    @pytest.mark.asyncio
    async def test_is_migration_pending_before_baseline(self, db_conn_async):
        """Test that migrations before baseline are not pending."""
        # Migration 001 is before baseline 002
        result = await dbapi.is_migration_pending(db_conn_async, migration_version="001_old_migration")

        assert result is False, "Migrations before baseline should not be pending"

    @pytest.mark.asyncio
    async def test_is_migration_pending_at_baseline(self, db_conn_async):
        """Test that migration at baseline is not pending."""
        # Migration 002 is at the baseline
        result = await dbapi.is_migration_pending(db_conn_async, migration_version="002_test_migration")

        assert result is False, "Migration at baseline should not be pending"

    @pytest.mark.asyncio
    async def test_is_migration_pending_after_baseline(self, db_conn_async):
        """Test that migrations after baseline are pending if not applied."""
        # Migration 003 is after baseline 002
        result = await dbapi.is_migration_pending(db_conn_async, migration_version="003_new_migration")

        assert result is True, "Migrations after baseline should be pending if not applied"

    @pytest.mark.asyncio
    async def test_is_migration_pending_after_baseline_already_applied(self, db_conn_async):
        """Test that applied migrations are not pending even if after baseline."""
        # Apply migration 003
        async with db_conn_async.transaction():
            await db_conn_async.execute("""
                INSERT INTO schema_migrations (version, description, applied_at)
                VALUES ('003_new_migration', 'test migration', NOW())
            """)

        result = await dbapi.is_migration_pending(db_conn_async, migration_version="003_new_migration")

        assert result is False, "Applied migrations should not be pending"

        # Cleanup
        async with db_conn_async.transaction():
            await db_conn_async.execute("DELETE FROM schema_migrations WHERE version = '003_new_migration'")

    @pytest.mark.asyncio
    async def test_is_migration_pending_baseline_marker_itself(self, db_conn_async):
        """Test that the baseline marker itself is never pending."""
        result = await dbapi.is_migration_pending(db_conn_async, migration_version="000_SCHEMA_BASELINE")

        assert result is False, "Baseline marker itself should never be pending"

    @pytest.mark.asyncio
    async def test_is_migration_pending_no_baseline(self, db_conn_async):
        """Test that without baseline, unapplied migrations are pending."""
        # Remove baseline
        async with db_conn_async.transaction():
            await db_conn_async.execute("DELETE FROM schema_migrations WHERE version = '000_SCHEMA_BASELINE'")

        result = await dbapi.is_migration_pending(db_conn_async, migration_version="001_some_migration")

        assert result is True, "Without baseline, unapplied migrations should be pending"

    @pytest.mark.asyncio
    async def test_is_migration_pending_double_digit_versions(self, db_conn_async):
        """Test that numeric comparison works correctly for double-digit versions."""
        # Set baseline to 009
        async with db_conn_async.transaction():
            await db_conn_async.execute("""
                UPDATE schema_migrations
                SET description = '009_baseline'
                WHERE version = '000_SCHEMA_BASELINE'
            """)

        # 010 should be pending (after 009)
        result_010 = await dbapi.is_migration_pending(db_conn_async, migration_version="010_after")
        # 008 should not be pending (before 009)
        result_008 = await dbapi.is_migration_pending(db_conn_async, migration_version="008_before")

        assert result_010 is True, "010 should be pending after baseline 009"
        assert result_008 is False, "008 should not be pending (before baseline 009)"

    @pytest.mark.asyncio
    async def test_get_migration_status(self, db_conn_async):
        """Test get_migration_status() returns correct summary."""
        # Add a couple of applied migrations
        async with db_conn_async.transaction():
            await db_conn_async.execute("""
                INSERT INTO schema_migrations (version, description, applied_at)
                VALUES
                    ('001_first', 'first migration', NOW()),
                    ('002_test_migration', 'second migration', NOW())
                ON CONFLICT (version) DO NOTHING
            """)

        results = await dbapi.get_migration_status(db_conn_async)
        assert results, "Should return results"
        assert len(results) > 0, "Should have at least one result"

        result = results[0]
        baseline_version = result.baseline_version
        applied_count = result.applied_count
        has_baseline = result.has_baseline

        assert baseline_version == "002_test_migration", (
            f"Baseline should be '002_test_migration', got '{baseline_version}'"
        )
        assert applied_count == 2, f"Should have 2 applied migrations (excluding baseline marker), got {applied_count}"
        assert has_baseline is True, "has_baseline should be True"

        # Cleanup
        async with db_conn_async.transaction():
            await db_conn_async.execute("""
                DELETE FROM schema_migrations
                WHERE version IN ('001_first', '002_test_migration')
            """)

    @pytest.mark.asyncio
    async def test_get_migration_status_no_baseline(self, db_conn_async):
        """Test get_migration_status() when no baseline exists."""
        # Remove baseline
        async with db_conn_async.transaction():
            await db_conn_async.execute("DELETE FROM schema_migrations WHERE version = '000_SCHEMA_BASELINE'")

        results = await dbapi.get_migration_status(db_conn_async)
        assert results, "Should return results even without baseline"
        assert len(results) > 0, "Should have at least one result"

        result = results[0]
        baseline_version = result.baseline_version
        has_baseline = result.has_baseline

        assert baseline_version is None, "Baseline should be NULL"
        assert has_baseline is False, "has_baseline should be False"

    @pytest.mark.asyncio
    async def test_baseline_marker_upsert(self, db_conn_async):
        """Test that baseline marker can be updated (ON CONFLICT DO UPDATE)."""
        # Try to insert a new baseline value
        async with db_conn_async.transaction():
            await db_conn_async.execute("""
                INSERT INTO schema_migrations (version, description, applied_at)
                VALUES ('000_SCHEMA_BASELINE', '005_updated_migration', NOW())
                ON CONFLICT (version) DO UPDATE SET description = EXCLUDED.description
            """)

        result = await dbapi.get_baseline_version(db_conn_async)

        assert result == "005_updated_migration", (
            f"Baseline should be updated to '005_updated_migration', got '{result}'"
        )
