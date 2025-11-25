-- func/920_audit_log.sql
-- Functions for generic audit logging

-- Function to create an audit log entry
-- RBAC: exempt_read
CREATE OR REPLACE FUNCTION create_audit_log(
    p_system_type TEXT,
    p_operation_type TEXT,
    p_entity_id UUID DEFAULT NULL,
    p_entity_type TEXT DEFAULT NULL,
    p_actor_user_id UUID DEFAULT NULL,
    p_direction audit_direction DEFAULT 'internal',
    p_operation_data JSONB DEFAULT '{}'
) RETURNS audit_log
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_audit_log audit_log;
BEGIN
    INSERT INTO audit_log (
        system_type,
        operation_type,
        entity_id,
        entity_type,
        actor_user_id,
        direction,
        operation_data,
        status,
        started_at
    ) VALUES (
        p_system_type,
        p_operation_type,
        p_entity_id,
        p_entity_type,
        p_actor_user_id,
        p_direction,
        p_operation_data,
        'pending',
        now()
    ) RETURNING * INTO v_audit_log;

    RETURN v_audit_log;
END;
$$;

-- Function to update audit log entry with result
-- RBAC: exempt_read
CREATE OR REPLACE FUNCTION update_audit_log(
    p_audit_log_id UUID,
    p_status audit_status,
    p_result_data JSONB DEFAULT NULL,
    p_error_details TEXT DEFAULT NULL
) RETURNS audit_log
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_audit_log audit_log;
BEGIN
    UPDATE audit_log
    SET
        status = p_status,
        result_data = p_result_data,
        error_details = p_error_details,
        completed_at = now()
    WHERE id = p_audit_log_id
    RETURNING * INTO v_audit_log;

    IF v_audit_log.id IS NULL THEN
        RAISE EXCEPTION 'Audit log entry with ID % not found', p_audit_log_id USING ERRCODE = 'XE404';
    END IF;

    RETURN v_audit_log;
END;
$$;

-- Function to get audit logs for a specific user (with RBAC)
-- RBAC: self_scope
CREATE OR REPLACE FUNCTION get_user_audit_logs(
    p_acting_user_id UUID,
    p_user_id UUID,
    p_system_type TEXT DEFAULT NULL,
    p_operation_type TEXT DEFAULT NULL,
    p_start_date TIMESTAMPTZ DEFAULT NULL,
    p_end_date TIMESTAMPTZ DEFAULT NULL,
    p_limit INTEGER DEFAULT 100,
    p_offset INTEGER DEFAULT 0
) RETURNS SETOF audit_log
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
BEGIN
    -- Users can only view their own audit logs
    IF p_acting_user_id != p_user_id THEN
        RAISE EXCEPTION 'Access denied. Users can only view their own audit logs.' USING ERRCODE = 'XE403';
    END IF;

    RETURN QUERY
    SELECT *
    FROM audit_log
    WHERE actor_user_id = p_user_id
      AND (p_system_type IS NULL OR system_type = p_system_type)
      AND (p_operation_type IS NULL OR operation_type = p_operation_type)
      AND (p_start_date IS NULL OR created_at >= p_start_date)
      AND (p_end_date IS NULL OR created_at <= p_end_date)
    ORDER BY created_at DESC
    LIMIT p_limit
    OFFSET p_offset;
END;
$$;

-- Function for system operations to create audit logs without user context
-- RBAC: system_global
CREATE OR REPLACE FUNCTION create_system_audit_log(
    p_system_type TEXT,
    p_operation_type TEXT,
    p_entity_id UUID DEFAULT NULL,
    p_entity_type TEXT DEFAULT NULL,
    p_direction audit_direction DEFAULT 'internal',
    p_operation_data JSONB DEFAULT '{}'
) RETURNS audit_log
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
BEGIN
    RETURN create_audit_log(
        p_system_type := p_system_type,
        p_operation_type := p_operation_type,
        p_entity_id := p_entity_id,
        p_entity_type := p_entity_type,
        p_actor_user_id := NULL,  -- System operations have no actor
        p_direction := p_direction,
        p_operation_data := p_operation_data
    );
END;
$$;

/**
 * Get audit log statistics for monitoring
 * Used for correlation metrics and system health monitoring
 */
-- RBAC: system_global
CREATE OR REPLACE FUNCTION get_audit_log_statistics(
    p_system_type TEXT,
    p_operation_types TEXT[],
    p_hours_back INTEGER DEFAULT 24
) RETURNS TABLE (
    operation_type TEXT,
    status TEXT,
    count BIGINT,
    avg_processing_time_ms NUMERIC,
    max_processing_time_ms NUMERIC
)
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
BEGIN
    RETURN QUERY
    SELECT
        a.operation_type::TEXT,
        COALESCE(a.status::TEXT, 'pending')::TEXT,
        COUNT(*)::BIGINT,
        ROUND(AVG(EXTRACT(EPOCH FROM (a.completed_at - a.started_at)) * 1000), 2) AS avg_processing_time_ms,
        ROUND(MAX(EXTRACT(EPOCH FROM (a.completed_at - a.started_at)) * 1000), 2) AS max_processing_time_ms
    FROM audit_log a
    WHERE a.system_type = p_system_type
        AND (p_operation_types IS NULL OR a.operation_type = ANY(p_operation_types))
        AND a.started_at >= (now() - (p_hours_back || ' hours')::INTERVAL)
        AND a.completed_at IS NOT NULL
    GROUP BY a.operation_type, a.status
    ORDER BY a.operation_type, a.status;
END;
$$;

/**
 * Count audit log entries for monitoring
 * Used for message counting and metrics
 */
-- RBAC: system_global
CREATE OR REPLACE FUNCTION count_audit_log_entries(
    p_system_type TEXT,
    p_operation_type TEXT,
    p_hours_back INTEGER DEFAULT 24,
    p_status TEXT DEFAULT NULL
) RETURNS BIGINT
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_count BIGINT;
BEGIN
    SELECT COUNT(*)
    INTO v_count
    FROM audit_log
    WHERE system_type = p_system_type
        AND operation_type = p_operation_type
        AND started_at >= (now() - (p_hours_back || ' hours')::INTERVAL)
        AND (p_status IS NULL OR status::TEXT = p_status);

    RETURN v_count;
END;
$$;

/**
 * Get recent sync operations for health monitoring
 * Used for sync activity monitoring
 */
-- RBAC: system_global
CREATE OR REPLACE FUNCTION get_recent_sync_operations(
    p_system_type TEXT,
    p_operation_prefix TEXT,
    p_hours_back INTEGER DEFAULT 24,
    p_limit INTEGER DEFAULT 50
) RETURNS TABLE (
    operation_type TEXT,
    status TEXT,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    entity_type TEXT,
    entity_id UUID
)
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
BEGIN
    RETURN QUERY
    SELECT
        a.operation_type::TEXT,
        COALESCE(a.status::TEXT, 'pending')::TEXT,
        a.started_at,
        a.completed_at,
        a.entity_type::TEXT,
        a.entity_id
    FROM audit_log a
    WHERE a.system_type = p_system_type
        AND a.operation_type LIKE p_operation_prefix || '%'
        AND a.started_at >= (now() - (p_hours_back || ' hours')::INTERVAL)
    ORDER BY a.started_at DESC
    LIMIT p_limit;
END;
$$;

-- Comments for documentation
COMMENT ON FUNCTION create_audit_log IS 'Creates a new audit log entry for any system operation';
COMMENT ON FUNCTION update_audit_log IS 'Updates an existing audit log entry with results or error information';
COMMENT ON FUNCTION get_user_audit_logs IS 'Gets audit logs for a specific user with RBAC checks - users can only view their own logs';
COMMENT ON FUNCTION create_system_audit_log IS 'Creates audit logs for system operations without user context';
COMMENT ON FUNCTION get_audit_log_statistics IS 'Get audit log statistics for monitoring and metrics';
COMMENT ON FUNCTION count_audit_log_entries IS 'Count audit log entries for message counting and metrics';
COMMENT ON FUNCTION get_recent_sync_operations IS 'Get recent sync operations for health monitoring';
