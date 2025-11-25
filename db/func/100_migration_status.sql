-- Migration status helper functions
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

COMMENT ON FUNCTION is_migration_pending(TEXT) IS 'Check if a migration version is pending (after baseline and not applied)';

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
