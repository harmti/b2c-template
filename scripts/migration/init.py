#!/usr/bin/env python3
"""
Database Migration System Initialization

This script initializes the migration system for a project that doesn't
currently use migrations. It captures the current schema state as the
baseline and creates the migration start configuration.
"""

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def get_current_git_commit() -> str:
    """Get the current git commit hash."""
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
        return result.stdout.strip()[:8]  # Use short hash like b749084f
    except subprocess.CalledProcessError as e:
        raise Exception(f"Failed to get git commit hash: {e}") from e


def check_git_status() -> tuple[bool, str]:
    """Check if there are uncommitted changes."""
    try:
        result = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, check=True)
        has_changes = bool(result.stdout.strip())
        status_info = result.stdout.strip() if has_changes else ""
        return has_changes, status_info
    except subprocess.CalledProcessError:
        return False, ""


def create_migration_start_config(db_dir: Path, commit_hash: str) -> Path:
    """Create the 000_migration_start.conf file."""
    migrations_dir = db_dir / "migrations"
    migrations_dir.mkdir(exist_ok=True)

    config_file = migrations_dir / "000_migration_start.conf"

    if config_file.exists():
        raise Exception(f"Migration start configuration already exists: {config_file}")

    current_date = datetime.now().strftime("%Y-%m-%d")

    config_content = f"""# Migration system configuration
# DO NOT EDIT - This tracks the starting point for all migrations

migration_start:
  # The commit where migration system was initialized
  # This commit's schema represents the baseline state
  commit: {commit_hash}  # Migration system initialized
  date: {current_date}
  description: "Schema state when migration system was initialized"
  baseline_mode: minimal

# This commit represents the schema state at the time
# the migration system was first initialized.
# All future migrations build upon this base state.
#
# The schema at this commit + all migrations = current schema
"""

    config_file.write_text(config_content)
    return config_file


def create_schema_migrations_table(db_dir: Path) -> tuple[Path, bool]:
    """Create the schema_migrations table definition file.

    Returns:
        Tuple of (file_path, was_created)
    """
    schema_dir = db_dir / "schema"
    schema_file = schema_dir / "100_schema_migrations.sql"

    if schema_file.exists():
        print(f"  ℹ️  {schema_file.name} already exists, skipping")
        return schema_file, False

    content = """-- Schema migration tracking table
-- This table tracks all applied database migrations

CREATE TABLE IF NOT EXISTS schema_migrations (
    version VARCHAR(255) PRIMARY KEY,
    description TEXT,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    execution_time_ms INTEGER,
    applied_by TEXT DEFAULT current_user
);

-- Index for quick lookups of recent migrations
CREATE INDEX idx_schema_migrations_applied_at ON schema_migrations(applied_at DESC);

-- Function deployment tracking table
-- Tracks when functions are deployed independently of schema migrations
CREATE TABLE IF NOT EXISTS function_deployments (
    deployment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    functions_hash TEXT NOT NULL,
    deployed_at TIMESTAMPTZ DEFAULT NOW(),
    function_count INTEGER,
    deployed_by TEXT DEFAULT current_user
);

-- Index for quick lookups of recent deployments
CREATE INDEX idx_function_deployments_deployed_at ON function_deployments(deployed_at DESC);

-- Comments for documentation
COMMENT ON TABLE schema_migrations IS 'Tracks applied database schema migrations';
COMMENT ON COLUMN schema_migrations.version IS
    'Unique migration version identifier (e.g., 001_baseline, 002_add_user_email)';
COMMENT ON COLUMN schema_migrations.description IS 'Human-readable description of the migration';
COMMENT ON COLUMN schema_migrations.applied_at IS 'Timestamp when the migration was applied';
COMMENT ON COLUMN schema_migrations.execution_time_ms IS
    'Time taken to execute the migration in milliseconds';
COMMENT ON COLUMN schema_migrations.applied_by IS 'Database user who applied the migration';

COMMENT ON TABLE function_deployments IS 'Tracks function deployments independently of schema migrations';
COMMENT ON COLUMN function_deployments.deployment_id IS 'Unique identifier for this deployment';
COMMENT ON COLUMN function_deployments.functions_hash IS 'Hash of all deployed functions for change detection';
COMMENT ON COLUMN function_deployments.deployed_at IS 'Timestamp when functions were deployed';
COMMENT ON COLUMN function_deployments.function_count IS 'Number of functions deployed';
COMMENT ON COLUMN function_deployments.deployed_by IS 'Database user who deployed the functions';

-- Note: Baseline marker will be added automatically when first migration is generated
-- The baseline marker tracks which migration version is "baked into" the schema files.
"""

    schema_file.write_text(content)
    return schema_file, True


def create_migration_status_functions(db_dir: Path) -> tuple[Path, bool]:
    """Create the migration status SQL helper functions file.

    Returns:
        Tuple of (file_path, was_created)
    """
    func_dir = db_dir / "func"
    func_file = func_dir / "100_migration_status.sql"

    if func_file.exists():
        print(f"  ℹ️  {func_file.name} already exists, skipping")
        return func_file, False

    content = """-- Migration status helper functions
-- These functions encapsulate the baseline tracking logic in SQL,
-- providing a single source of truth for migration status queries.

-- Get the baseline version (which migration is "baked into" schema files)
-- Returns the migration version that represents the current state of schema files.
-- When db-reset-dev runs, it creates tables from schema files, not migrations.
-- This baseline tells us which migrations are already included in those files.
--
-- Returns: Migration version (e.g., '002_add_external_invoices_table...')
--          NULL if no baseline is set
CREATE OR REPLACE FUNCTION get_baseline_version()
RETURNS TEXT
LANGUAGE SQL
STABLE
AS $$
    SELECT description
    FROM schema_migrations
    WHERE version = '000_SCHEMA_BASELINE';
$$;

COMMENT ON FUNCTION get_baseline_version() IS 'Returns the baseline migration version baked into schema files';

-- Check if a migration is pending (after baseline and not applied)
-- A migration is pending if:
-- 1. It has not been applied yet (not in schema_migrations), AND
-- 2. It comes after the baseline version (numerically greater)
--
-- Args:
--   p_migration_version: The migration version to check (e.g., '003_add_new_table')
--
-- Returns: TRUE if migration is pending, FALSE otherwise
CREATE OR REPLACE FUNCTION is_migration_pending(p_migration_version TEXT)
RETURNS BOOLEAN
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    v_baseline TEXT;
    v_baseline_num INTEGER;
    v_migration_num INTEGER;
BEGIN
    -- Skip the baseline marker itself
    IF p_migration_version = '000_SCHEMA_BASELINE' THEN
        RETURN FALSE;
    END IF;

    -- If already applied, not pending
    IF EXISTS (SELECT 1 FROM schema_migrations WHERE version = p_migration_version) THEN
        RETURN FALSE;
    END IF;

    -- Get baseline version
    v_baseline := get_baseline_version();

    -- If no baseline set, any unapplied migration is pending
    IF v_baseline IS NULL THEN
        RETURN TRUE;
    END IF;

    -- Extract numeric prefixes for comparison
    -- '002_description' -> 2, '010_other' -> 10
    BEGIN
        v_baseline_num := split_part(v_baseline, '_', 1)::INTEGER;
        v_migration_num := split_part(p_migration_version, '_', 1)::INTEGER;
    EXCEPTION
        WHEN OTHERS THEN
            -- If we can't parse the numbers, consider it pending to be safe
            RETURN TRUE;
    END;

    -- Migration is pending if it comes after the baseline
    RETURN v_migration_num > v_baseline_num;
END;
$$;

COMMENT ON FUNCTION is_migration_pending(TEXT) IS
    'Check if a migration version is pending (after baseline and not applied)';

-- Get migration status summary
-- Returns a summary of the current migration state including baseline info.
--
-- Returns: A record with:
--   baseline_version: The baseline migration (what's in schema files)
--   applied_count: Number of migrations applied (excluding baseline marker)
--   has_baseline: Whether baseline marker exists
CREATE OR REPLACE FUNCTION get_migration_status()
RETURNS TABLE(
    baseline_version TEXT,
    applied_count BIGINT,
    has_baseline BOOLEAN
)
LANGUAGE SQL
STABLE
AS $$
    SELECT
        get_baseline_version() as baseline_version,
        COUNT(*)::BIGINT as applied_count,
        get_baseline_version() IS NOT NULL as has_baseline
    FROM schema_migrations
    WHERE version != '000_SCHEMA_BASELINE';
$$;

COMMENT ON FUNCTION get_migration_status() IS 'Get summary of migration status including baseline info';
"""

    func_file.write_text(content)
    return func_file, True


def validate_environment(db_dir: Path) -> None:
    """Validate that the environment is ready for migration initialization."""
    # Check if db directory exists
    if not db_dir.exists():
        raise Exception(f"Database directory does not exist: {db_dir}")

    # Check if schema directory exists
    schema_dir = db_dir / "schema"
    if not schema_dir.exists():
        raise Exception(f"Schema directory does not exist: {schema_dir}")

    # Check if there are any schema files
    schema_files = list(schema_dir.glob("*.sql"))
    if not schema_files:
        raise Exception(f"No schema files found in: {schema_dir}")

    # Check if we're in a git repository
    try:
        subprocess.run(["git", "rev-parse", "--git-dir"], capture_output=True, check=True)
    except subprocess.CalledProcessError:
        raise Exception("Not in a git repository. Migration system requires git for tracking baseline state.")


def _handle_git_status_check(has_changes: bool, status_info: str, force: bool) -> None:
    """Handle git status validation and user guidance."""
    if has_changes and not force:
        print("  ❌ You have uncommitted changes:")
        print("     " + "\\n     ".join(status_info.split("\\n")))
        print("")
        print("  🔧 Recommended approach:")
        print("     1. Commit your current changes")
        print("     2. Run migration-init again")
        print("     3. This ensures a clean baseline state")
        print("")
        print("  ⚠️  Or use --force to initialize anyway (not recommended)")
        sys.exit(1)

    if has_changes:
        print("  ⚠️  Initializing with uncommitted changes (--force specified)")
    else:
        print("  ✅ Working directory is clean")


def _print_success_message(config_file: Path, created_files: list[Path]) -> None:
    """Print success message and next steps."""
    print("")
    print("🎉 Migration System Initialized Successfully!")
    print("")
    print("📚 Created files:")
    for file_path in created_files:
        print(f"  • {file_path}")
    print("")
    print("📚 What happens now:")
    print("  • Your current schema state is captured as the baseline")
    print("  • Migration infrastructure (tables + functions) is ready")
    print("  • Future schema changes should be followed by 'make migration-generate'")
    print("  • Migrations will track changes from this point forward")
    print("")
    print("🔧 Next steps:")
    print("  1. Commit the new migration files:")
    print(f"     git add {config_file.parent.relative_to(config_file.parent.parent.parent)}")
    for file_path in created_files:
        if file_path != config_file:
            print(f"     git add {file_path}")
    print('     git commit -m "db: Initialize migration system"')
    print("")
    print("  2. Make schema changes as needed")
    print("  3. Generate migrations:")
    print('     make migration-generate MSG="description of changes"')
    print("")
    print("  4. Apply migrations:")
    print("     make migrate")


def main():
    """Initialize the migration system."""
    parser = argparse.ArgumentParser(description="Initialize database migration system")
    parser.add_argument("--db-dir", type=Path, default="db", help="Database directory (default: db)")
    parser.add_argument("--force", action="store_true", help="Initialize even with uncommitted changes")

    args = parser.parse_args()

    print("🚀 Initializing Database Migration System")
    print("=" * 50)

    try:
        # Validate environment
        print("📋 Validating environment...")
        validate_environment(args.db_dir)
        print("  ✅ Database directory structure looks good")

        # Check git status
        print("🔍 Checking git status...")
        has_changes, status_info = check_git_status()
        _handle_git_status_check(has_changes, status_info, args.force)

        # Get current commit
        print("📝 Getting current git commit...")
        commit_hash = get_current_git_commit()
        print(f"  ✅ Using commit: {commit_hash}")

        # Create migration start config
        print("⚙️  Creating migration start configuration...")
        config_file = create_migration_start_config(args.db_dir, commit_hash)
        print(f"  ✅ Created: {config_file}")

        # Create SQL infrastructure files
        created_files = [config_file]

        print("⚙️  Creating migration infrastructure files...")
        schema_file, schema_created = create_schema_migrations_table(args.db_dir)
        if schema_created:
            print(f"  ✅ Created: {schema_file}")
            created_files.append(schema_file)

        func_file, func_created = create_migration_status_functions(args.db_dir)
        if func_created:
            print(f"  ✅ Created: {func_file}")
            created_files.append(func_file)

        _print_success_message(config_file, created_files)

    except Exception as e:
        print(f"❌ Failed to initialize migration system: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
