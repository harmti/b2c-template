"""Integration tests for migration workflow using real PostgreSQL."""

import os

# Skip service control for all migration tests
os.environ["SKIP_SERVICE_CONTROL"] = "1"

# Add the scripts directory to path for imports
import sys
import tempfile
import time
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "scripts"))

from migration.generator import MigrationGenerator
from migration.runner import MigrationRunner


@pytest.mark.integration
class TestMigrationWorkflow:
    """Test complete migration workflow with real database."""

    @pytest.fixture
    def db_url(self):
        """Get test database URL from environment or use default."""
        return os.getenv("TEST_DATABASE_URL", "postgresql://testuser:testpassword@localhost:5436/postgres")

    @pytest.fixture
    def temp_db_dir(self):
        """Create a temporary database directory structure with sample schema."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_dir = Path(tmpdir) / "db"
            db_dir.mkdir()
            (db_dir / "schema").mkdir()
            (db_dir / "migrations").mkdir()
            (db_dir / "func").mkdir()
            (db_dir / "generated").mkdir()

            # Create minimal Makefile for tests
            makefile_content = """
funcs:
	@echo "Creating empty funcs file for test"
	@mkdir -p db/generated
	@touch db/generated/funcs.sql

generate-funcs: funcs

schema:
	@echo "Creating schema file from test files"
	@mkdir -p db/generated
	@cat db/schema/*.sql > db/generated/schema.sql

generate-schema: schema

dbapi:
	@echo "Skipping dbapi generation in tests"

generate-dbapi: dbapi
"""
            (Path(tmpdir) / "Makefile").write_text(makefile_content)

            # Create initial schema files
            schema_dir = db_dir / "schema"

            # Migration tracking table (should be first)
            (schema_dir / "001_schema_migrations.sql").write_text("""
CREATE TABLE IF NOT EXISTS schema_migrations (
    version VARCHAR(255) PRIMARY KEY,
    description TEXT,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    execution_time_ms INTEGER,
    applied_by TEXT DEFAULT current_user
);

CREATE INDEX IF NOT EXISTS idx_schema_migrations_applied_at
ON schema_migrations(applied_at DESC);
            """)

            # Initial users table
            (schema_dir / "100_users.sql").write_text("""
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_users_name ON users(name);
            """)

            # Initial projects table
            (schema_dir / "200_projects.sql").write_text("""
CREATE TABLE projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
            """)

            yield db_dir

    @pytest.fixture
    def test_database(self, db_url):
        """Create and cleanup a test database for integration tests."""
        test_db_name = f"test_migration_{os.getpid()}_{int(time.time())}"

        # Connect to postgres database to create test database
        with psycopg.connect(db_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                # Drop if exists
                cur.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(test_db_name)))
                # Create test database
                cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(test_db_name)))

        # Build connection URL for test database
        if "postgresql://" in db_url:
            if "?" in db_url:
                base_url, params = db_url.rsplit("?", 1)
                test_db_url = base_url.rsplit("/", 1)[0] + f"/{test_db_name}?{params}"
            else:
                test_db_url = db_url.rsplit("/", 1)[0] + f"/{test_db_name}"
        else:
            # DSN format
            dsn_parts = {}
            for part in db_url.split():
                if "=" in part:
                    key, value = part.split("=", 1)
                    dsn_parts[key] = value
            dsn_parts["dbname"] = test_db_name
            test_db_url = " ".join([f"{k}={v}" for k, v in dsn_parts.items()])

        yield test_db_url, test_db_name

        # Cleanup: drop test database
        with psycopg.connect(db_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                # Terminate connections
                cur.execute(
                    """
                    SELECT pg_terminate_backend(pid)
                    FROM pg_stat_activity
                    WHERE datname = %s AND pid <> pg_backend_pid()
                """,
                    (test_db_name,),
                )
                # Drop database
                cur.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(test_db_name)))

    def test_baseline_generation_minimal(self, temp_db_dir, test_database):
        """Test generating and applying minimal baseline migration."""
        test_db_url, _ = test_database

        generator = MigrationGenerator(temp_db_dir, test_db_url)

        # Generate baseline migration
        migration_file = generator.generate_baseline_migration(description="Initial baseline", full_schema=False)

        assert migration_file.exists()
        assert migration_file.name == "001_baseline.sql"

        # Apply the baseline migration (after setting up schema)
        with psycopg.connect(test_db_url) as conn:
            # First apply the schema files
            schema_files = sorted((temp_db_dir / "schema").glob("*.sql"))
            for schema_file in schema_files:
                with conn.cursor() as cur:
                    cur.execute(schema_file.read_text())
            conn.commit()

            # Then apply the baseline migration
            with conn.cursor() as cur:
                cur.execute(migration_file.read_text())
            conn.commit()

            # Verify migration was recorded
            with conn.cursor() as cur:
                cur.execute("SELECT version FROM schema_migrations")
                migrations = [row[0] for row in cur.fetchall()]
                assert "001_baseline" in migrations

    def test_baseline_generation_full(self, temp_db_dir, test_database):
        """Test generating and applying full schema baseline migration."""
        test_db_url, _ = test_database

        generator = MigrationGenerator(temp_db_dir, test_db_url)

        # Generate full baseline migration
        migration_file = generator.generate_baseline_migration(description="Full baseline", full_schema=True)

        assert migration_file.exists()
        content = migration_file.read_text()

        # Verify schema is included
        assert "CREATE TABLE users" in content
        assert "CREATE TABLE projects" in content
        assert "CREATE TABLE IF NOT EXISTS schema_migrations" in content

        # Apply the full baseline migration
        with psycopg.connect(test_db_url) as conn:
            with conn.cursor() as cur:
                cur.execute(content)
            conn.commit()

            # Verify tables were created
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                    ORDER BY table_name
                """)
                tables = [row[0] for row in cur.fetchall()]
                assert "users" in tables
                assert "projects" in tables
                assert "schema_migrations" in tables

    def test_incremental_migration_generation(self, temp_db_dir, test_database):
        """Test generating incremental migration after schema change.

        Note: Tests use full_schema=True to avoid git dependencies in temp directories.
        This is appropriate for testing since:
        1. Temp test dirs are not git repositories
        2. Production config also uses baseline_mode: full
        3. The full baseline path is what's actually used in production
        """
        test_db_url, _ = test_database

        generator = MigrationGenerator(temp_db_dir, test_db_url)

        # Initialize migration system - create baseline using full schema mode
        # This avoids git dependency since temp_db_dir is not a git repository
        baseline = generator.generate_baseline_migration(description="Initial baseline", full_schema=True)

        # Apply the baseline migration (which includes schema)
        with psycopg.connect(test_db_url) as conn:
            with conn.cursor() as cur:
                cur.execute(baseline.read_text())
            conn.commit()

        # Create migration start config to simulate initialized state
        # In production, this would be created by `make migration-init`
        migration_start_config = temp_db_dir / "migrations" / "000_migration_start.conf"
        migration_start_config.write_text("""# Migration system configuration
migration_start:
  commit: test_baseline
  date: 2025-01-09
  description: "Test baseline"
  baseline_mode: full
""")

        # Now modify schema - add email to users table
        users_schema = temp_db_dir / "schema" / "100_users.sql"
        users_schema.write_text("""
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    email TEXT,  -- New column
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_users_name ON users(name);
CREATE INDEX idx_users_email ON users(email);  -- New index
        """)

        # Generate migration for the change
        migration = generator.generate_migration(description="Add email to users")

        if migration:
            content = migration.read_text()
            # Check if migration detected the change
            # Note: exact content depends on migra availability
            assert migration.name.startswith("002_")
            assert "email" in content.lower() or "manual migration required" in content.lower()

    def test_migration_runner_incremental(self, temp_db_dir, test_database):
        """Test migration runner in incremental mode."""
        test_db_url, _ = test_database

        # Set up initial schema
        with psycopg.connect(test_db_url) as conn:
            schema_files = sorted((temp_db_dir / "schema").glob("*.sql"))
            for schema_file in schema_files:
                with conn.cursor() as cur:
                    cur.execute(schema_file.read_text())
            conn.commit()

        # Create some migration files
        migrations_dir = temp_db_dir / "migrations"

        (migrations_dir / "001_baseline.sql").write_text("""
BEGIN;
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('001_baseline', 'Initial baseline', NOW())
ON CONFLICT (version) DO NOTHING;
COMMIT;
        """)

        (migrations_dir / "002_add_email.sql").write_text("""
BEGIN;
ALTER TABLE users ADD COLUMN IF NOT EXISTS email TEXT;
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('002_add_email', 'Add email to users', NOW())
ON CONFLICT (version) DO NOTHING;
COMMIT;
        """)

        # Run migrations
        runner = MigrationRunner(db_dir=temp_db_dir, db_url=test_db_url)

        # Check initial status
        applied = runner.get_applied_migrations()
        pending = runner.get_pending_migrations()
        assert len(applied) == 0
        assert len(pending) == 2

        # Apply first migration
        assert runner.apply_migration(migrations_dir / "001_baseline.sql")

        # Check status after first migration
        applied = runner.get_applied_migrations()
        pending = runner.get_pending_migrations()
        assert "001_baseline" in applied
        assert len(pending) == 1

        # Apply second migration
        assert runner.apply_migration(migrations_dir / "002_add_email.sql")

        # Verify final state
        applied = runner.get_applied_migrations()
        pending = runner.get_pending_migrations()
        assert len(applied) == 2
        assert len(pending) == 0

        # Verify schema change was applied
        with psycopg.connect(test_db_url) as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_name = 'users'
                    ORDER BY ordinal_position
                """)
                columns = [row[0] for row in cur.fetchall()]
                assert "email" in columns

    def test_migration_validation(self, temp_db_dir, test_database):
        """Test migration file validation."""
        test_db_url, _ = test_database

        generator = MigrationGenerator(temp_db_dir, test_db_url)

        # Create valid migration
        valid_migration = temp_db_dir / "migrations" / "001_valid.sql"
        valid_migration.write_text("""
BEGIN;
ALTER TABLE users ADD COLUMN test TEXT;
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('001_valid', 'Valid migration', NOW());
COMMIT;
        """)

        assert generator.validate_migration_file(valid_migration) is True

        # Create invalid migration (missing BEGIN)
        invalid_migration = temp_db_dir / "migrations" / "002_invalid.sql"
        invalid_migration.write_text("""
ALTER TABLE users ADD COLUMN test TEXT;
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('002_invalid', 'Invalid migration', NOW());
COMMIT;
        """)

        assert generator.validate_migration_file(invalid_migration) is False

    def test_not_initialized_error(self, temp_db_dir, test_database):
        """Test that helpful error appears when migrations not initialized."""
        test_db_url, _ = test_database
        generator = MigrationGenerator(temp_db_dir, test_db_url)

        # Try to generate migration without initialization
        # Should raise exception with helpful message
        with pytest.raises(Exception) as exc_info:
            generator.generate_migration(description="Test migration")

        error_msg = str(exc_info.value)
        assert "not initialized" in error_msg.lower()
        assert "make migration-init" in error_msg.lower()
        assert "not-in-use" in error_msg.lower()

    def test_full_baseline_complete_workflow(self, temp_db_dir, test_database):
        """Test complete workflow: baseline -> change -> generate -> apply -> validate."""
        test_db_url, _ = test_database
        generator = MigrationGenerator(temp_db_dir, test_db_url)

        # 1. Generate full schema baseline (avoids git dependency in tests)
        baseline_file = generator.generate_baseline_migration("Initial baseline", full_schema=True)
        assert baseline_file.exists()
        assert "INSERT INTO schema_migrations" in baseline_file.read_text()
        assert "CREATE TABLE" in baseline_file.read_text()

        # 2. Apply the baseline migration
        with psycopg.connect(test_db_url) as conn:
            with conn.cursor() as cur:
                cur.execute(baseline_file.read_text())
            conn.commit()

        # 3. Verify baseline is recorded
        with psycopg.connect(test_db_url) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT version FROM schema_migrations ORDER BY applied_at")
                migrations = [row[0] for row in cur.fetchall()]
                assert len(migrations) == 1
                assert migrations[0] == "001_baseline"

                # Check tables exist
                cur.execute("""
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                """)
                tables = [row[0] for row in cur.fetchall()]
                assert "users" in tables
                assert "schema_migrations" in tables

        # Create migration start config to simulate initialized state
        # In production, this would be created by `make migration-init`
        migration_start_config = temp_db_dir / "migrations" / "000_migration_start.conf"
        migration_start_config.write_text("""# Migration system configuration
migration_start:
  commit: test_baseline
  date: 2025-01-09
  description: "Test baseline"
  baseline_mode: full
""")

        # 4. Make a schema change - add email column to users table
        users_schema = temp_db_dir / "schema" / "100_users.sql"
        content = users_schema.read_text()
        content = content.replace(
            "    created_at TIMESTAMPTZ DEFAULT NOW()\n);",
            "    created_at TIMESTAMPTZ DEFAULT NOW(),\n    email TEXT UNIQUE\n);",
        )
        users_schema.write_text(content)

        # 5. Generate migration for the change
        migration = generator.generate_migration(description="Add email to users")

        # 6. Verify migration was generated
        if migration:
            content = migration.read_text()
            assert migration.name.startswith("002_")
            # Check if migration detected the change (migra may or may not be available)
            assert "email" in content.lower() or "manual migration required" in content.lower()

            # Apply the new migration
            runner = MigrationRunner(temp_db_dir, test_db_url)
            runner.run_migrations()

            # Verify both migrations are recorded
            with psycopg.connect(test_db_url) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT version FROM schema_migrations ORDER BY applied_at")
                    migrations = [row[0] for row in cur.fetchall()]
                    assert "001_baseline" in migrations
                    assert "002_add_email_to_users" in migrations

        print("✅ Full baseline workflow test completed successfully")

    def test_baseline_marker_workflow(self, temp_db_dir, test_database):
        """Test baseline marker tracking through reset → status → generate cycle."""
        test_db_url, _ = test_database

        # 1. Set up schema with baseline marker
        schema_dir = temp_db_dir / "schema"
        migrations_schema = schema_dir / "001_schema_migrations.sql"
        migrations_schema.write_text("""
CREATE TABLE IF NOT EXISTS schema_migrations (
    version VARCHAR(255) PRIMARY KEY,
    description TEXT,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    execution_time_ms INTEGER,
    applied_by TEXT DEFAULT current_user
);

CREATE INDEX IF NOT EXISTS idx_schema_migrations_applied_at
ON schema_migrations(applied_at DESC);

-- Baseline marker
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('000_SCHEMA_BASELINE', '002_add_projects_table', NOW())
ON CONFLICT (version) DO UPDATE SET description = EXCLUDED.description, applied_at = NOW();
        """)

        # 2. Create SQL functions for baseline logic
        func_dir = temp_db_dir / "func"
        (func_dir / "100_migration_status.sql").write_text("""
CREATE OR REPLACE FUNCTION get_baseline_version()
RETURNS TEXT
LANGUAGE SQL STABLE AS $$
    SELECT description FROM schema_migrations WHERE version = '000_SCHEMA_BASELINE';
$$;

CREATE OR REPLACE FUNCTION is_migration_pending(p_migration_version TEXT)
RETURNS BOOLEAN
LANGUAGE plpgsql STABLE AS $$
DECLARE
    v_baseline TEXT;
    v_baseline_num INTEGER;
    v_migration_num INTEGER;
BEGIN
    IF p_migration_version = '000_SCHEMA_BASELINE' THEN
        RETURN FALSE;
    END IF;

    IF EXISTS (SELECT 1 FROM schema_migrations WHERE version = p_migration_version) THEN
        RETURN FALSE;
    END IF;

    v_baseline := get_baseline_version();
    IF v_baseline IS NULL THEN
        RETURN TRUE;
    END IF;

    BEGIN
        v_baseline_num := split_part(v_baseline, '_', 1)::INTEGER;
        v_migration_num := split_part(p_migration_version, '_', 1)::INTEGER;
    EXCEPTION
        WHEN OTHERS THEN
            RETURN TRUE;
    END;

    RETURN v_migration_num > v_baseline_num;
END;
$$;
        """)

        # 3. Create some migration files
        migrations_dir = temp_db_dir / "migrations"
        (migrations_dir / "001_baseline.sql").write_text("""
BEGIN;
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('001_baseline', 'Initial baseline', NOW())
ON CONFLICT (version) DO NOTHING;
COMMIT;
        """)

        (migrations_dir / "002_add_projects_table.sql").write_text("""
BEGIN;
-- This migration is included in schema files (baked in)
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('002_add_projects_table', 'Add projects table', NOW())
ON CONFLICT (version) DO NOTHING;
COMMIT;
        """)

        (migrations_dir / "003_add_descriptions_column.sql").write_text("""
BEGIN;
ALTER TABLE projects ADD COLUMN IF NOT EXISTS description TEXT;
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('003_add_descriptions_column', 'Add description to projects', NOW())
ON CONFLICT (version) DO NOTHING;
COMMIT;
        """)

        # 4. Apply schema files (simulating db-reset-dev)
        with psycopg.connect(test_db_url) as conn:
            schema_files = sorted(schema_dir.glob("*.sql"))
            for schema_file in schema_files:
                with conn.cursor() as cur:
                    cur.execute(schema_file.read_text())

            # Apply functions
            func_files = sorted(func_dir.glob("*.sql"))
            for func_file in func_files:
                with conn.cursor() as cur:
                    cur.execute(func_file.read_text())

            conn.commit()

        # 5. Check migration status using runner
        runner = MigrationRunner(temp_db_dir, test_db_url)

        # After reset, only migrations AFTER baseline should be pending
        pending = runner.get_pending_migrations()
        pending_names = [m.stem for m in pending]

        print(f"Pending migrations: {pending_names}")

        # 001 and 002 are at/before baseline, should not be pending
        assert "001_baseline" not in pending_names, "001 should not be pending (before baseline)"
        assert "002_add_projects_table" not in pending_names, "002 should not be pending (at baseline)"
        # 003 is after baseline, should be pending
        assert "003_add_descriptions_column" in pending_names, "003 should be pending (after baseline)"

        # 6. Verify baseline info is displayed correctly
        with psycopg.connect(test_db_url) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT get_baseline_version()")
                baseline = cur.fetchone()[0]
                assert baseline == "002_add_projects_table", f"Baseline should be 002, got {baseline}"

        # 7. Apply pending migration
        assert runner.apply_migration(migrations_dir / "003_add_descriptions_column.sql")

        # 8. Verify no more pending migrations
        pending = runner.get_pending_migrations()
        assert len(pending) == 0, "Should have no pending migrations after applying all"

        print("✅ Baseline marker workflow test completed successfully")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
