-- Schema migration tracking table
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
COMMENT ON COLUMN schema_migrations.version IS 'Unique migration version identifier (e.g., 001_baseline, 002_add_user_email)';
COMMENT ON COLUMN schema_migrations.description IS 'Human-readable description of the migration';
COMMENT ON COLUMN schema_migrations.applied_at IS 'Timestamp when the migration was applied';
COMMENT ON COLUMN schema_migrations.execution_time_ms IS 'Time taken to execute the migration in milliseconds';
COMMENT ON COLUMN schema_migrations.applied_by IS 'Database user who applied the migration';

COMMENT ON TABLE function_deployments IS 'Tracks function deployments independently of schema migrations';
COMMENT ON COLUMN function_deployments.deployment_id IS 'Unique identifier for this deployment';
COMMENT ON COLUMN function_deployments.functions_hash IS 'Hash of all deployed functions for change detection';
COMMENT ON COLUMN function_deployments.deployed_at IS 'Timestamp when functions were deployed';
COMMENT ON COLUMN function_deployments.function_count IS 'Number of functions deployed';
COMMENT ON COLUMN function_deployments.deployed_by IS 'Database user who deployed the functions';
