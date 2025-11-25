-- System utility functions for health checks and diagnostics

-- RBAC: exempt_read
-- Function to perform basic health check
CREATE OR REPLACE FUNCTION db_health_check()
RETURNS INTEGER
LANGUAGE sql
STABLE
SECURITY DEFINER
AS $$
    SELECT 1;
$$;

COMMENT ON FUNCTION db_health_check() IS 'Simple health check that returns 1 if database is responsive.';

-- RBAC: exempt_read
-- Function to get database version information
CREATE OR REPLACE FUNCTION db_get_version()
RETURNS TEXT
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
AS $$
DECLARE
    version_string TEXT;
BEGIN
    SELECT setting INTO version_string FROM pg_settings WHERE name = 'server_version';
    RETURN version_string;
END;
$$;

COMMENT ON FUNCTION db_get_version() IS 'Returns the PostgreSQL server version string.';
