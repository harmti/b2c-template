-- Audit log types
CREATE TYPE audit_direction AS ENUM ('outbound', 'inbound', 'internal');
CREATE TYPE audit_status AS ENUM ('pending', 'success', 'failed', 'cancelled');

-- Generic system audit log for all operations
CREATE TABLE audit_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- What system/subsystem performed this operation
    system_type TEXT NOT NULL,       -- 'user_management', 'api', etc.
    operation_type TEXT NOT NULL,    -- 'user_login', 'user_update', 'api_request', etc.

    -- What entity this operation relates to
    entity_id UUID,                  -- user_id, resource_id, etc.
    entity_type TEXT,                -- 'user', 'resource', etc.

    -- Who performed this operation (if applicable)
    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,

    -- Operation details and context
    direction audit_direction,       -- 'outbound', 'inbound', 'internal'
    operation_data JSONB NOT NULL,   -- Complete operation data and parameters

    -- Status and results
    status audit_status NOT NULL DEFAULT 'pending',
    result_data JSONB,               -- Response data, results, outputs
    error_details TEXT,

    -- Timing information
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,

    -- Audit metadata
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Indexes for efficient querying
CREATE INDEX idx_audit_log_entity ON audit_log(entity_type, entity_id);
CREATE INDEX idx_audit_log_actor ON audit_log(actor_user_id);
CREATE INDEX idx_audit_log_system_operation ON audit_log(system_type, operation_type);
CREATE INDEX idx_audit_log_created_at ON audit_log(created_at);
CREATE INDEX idx_audit_log_status ON audit_log(status);

-- Comments for documentation
COMMENT ON TABLE audit_log IS 'Comprehensive audit log for all system operations across user management and API access';
COMMENT ON COLUMN audit_log.system_type IS 'The system or subsystem that performed this operation';
COMMENT ON COLUMN audit_log.operation_type IS 'The specific operation performed (e.g., user_login, user_update)';
COMMENT ON COLUMN audit_log.entity_id IS 'The UUID of the entity this operation relates to';
COMMENT ON COLUMN audit_log.entity_type IS 'The type of entity (e.g., user, resource)';
COMMENT ON COLUMN audit_log.actor_user_id IS 'The user who performed this operation (NULL for system operations)';
COMMENT ON COLUMN audit_log.direction IS 'Direction of the operation: outbound (to external system), inbound (from external system), or internal';
COMMENT ON COLUMN audit_log.operation_data IS 'Complete operation data including parameters, request bodies, etc.';
COMMENT ON COLUMN audit_log.result_data IS 'Response data, results, or outputs from the operation';
COMMENT ON COLUMN audit_log.error_details IS 'Error message if the operation failed';
