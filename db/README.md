# Database Structure and Conventions

This document outlines the conventions used for managing the database schema and functions within this B2C SaaS template.

## ⚠️ Critical: NO ALTER TABLE Statements

**sql2pyapi does NOT parse ALTER TABLE** - causes dataclass/database mismatches.

✅ **Correct**: Modify original CREATE TABLE directly
❌ **Wrong**: Use ALTER TABLE in separate files

When extending tables, edit the original schema file.

## Architecture Overview

We employ an architecture where direct SQL access from the application layer is replaced by a well-defined API layer consisting of PostgreSQL functions. This approach promotes:

* **Clear API Boundary:** SQL functions define the explicit contract between the application and the database.
* **Encapsulation:** Database logic is encapsulated within functions, hiding the underlying table structure.
* **Maintainability:** Changes to the underlying schema can often be made without affecting the application code, as long as the function signatures remain compatible.
* **Security:** Reduces the risk of SQL injection and allows for fine-grained permission control at the function level.
* **Type Safety:** SQL functions provide a basis for generating typed Python wrappers, improving code quality in the application layer.

## Core Data Model

The template follows a simple user-centric data model:

```
Users → [Your Domain Resources]
```

### Core Tables (4 Essential)

1. **schema_migrations** - Forward-only migration tracking
2. **function_deployments** - Function version tracking
3. **users** - Clerk authentication integration
4. **audit_log** - System-wide audit trail

### Key Design Principles

* **User-Centric:** Data is owned and controlled directly by users
* **Forward-Only Migrations:** Production-safe schema evolution
* **Audit Trail:** Complete operation logging for compliance

## Directory Structure

Database-related files are organized within the `db/` directory:

* `db/schema/`: SQL files defining the database schema (tables, types, constraints, indexes, triggers)
* `db/func/`: SQL files defining the database functions that form the API layer
* `db/generated/`: Auto-generated combined schema and function files (not in git)

## File Naming Conventions

SQL files within `schema/` and `func/` follow `<number>_<description>.sql` (e.g., `200_users.sql`).

* **Schema Files (`db/schema/`):** Numerical prefix is crucial for ordering. Running `make generate-schema` concatenates all files in numerical order into `db/generated/schema.sql`. Files define `CREATE TABLE`, `CREATE TYPE`, constraints, indexes, and triggers.

* **Function Files (`db/func/`):** Numerical prefix recommended for consistency. Running `make generate-funcs` concatenates into `db/generated/funcs.sql`. Files define `CREATE FUNCTION` for CRUD operations.

**Numbering Convention:**
* `100-199`: Infrastructure (migrations, deployments, utilities)
* `200-299`: Users and authentication
* `300+`: Your domain-specific resources

## Development Workflow

1. **Define/Modify Schema:** Update or create table definitions in `db/schema/`, ensuring correct numerical prefixes.
2. **Run `make generate-schema`:** Regenerate the consolidated `db/generated/schema.sql` file.
3. **Define/Modify Functions:** Create or update SQL functions in `db/func/` to expose operations on the schema.
4. **Run `make generate-funcs`:** Regenerate the consolidated `db/generated/funcs.sql` file.
5. **Generate Python API:** Run `make generate-dbapi` to create Python wrappers in `packages/db_api/`.
6. **Test:** Run `make test-unit-db` to test database functions.

## SQL-as-API Pattern

### Core Concept

All database operations are exposed through PostgreSQL functions. The application layer never writes direct SQL queries.

**Benefits:**
* Database logic is versioned and tested alongside schema
* Functions can be optimized independently
* Clear separation of concerns
* Type-safe Python API auto-generated from SQL

### Function Structure

Every function follows these patterns:

```sql
CREATE OR REPLACE FUNCTION function_name(
    p_acting_user_id UUID,  -- Who is performing the action
    p_param TEXT            -- Function-specific parameters
)
RETURNS table_name          -- Return type
LANGUAGE plpgsql
SECURITY DEFINER            -- Run with function owner privileges
AS $$
BEGIN
    -- 1. User Authentication Check
    IF NOT EXISTS (SELECT 1 FROM users WHERE id = p_acting_user_id) THEN
        RAISE EXCEPTION 'User not found' USING ERRCODE = 'XE403';
    END IF;

    -- 2. Business Logic: Perform the operation
    -- ... your logic here ...

    RETURN result;
END;
$$;
```

### Authorization Pattern

**User Authentication:**
```sql
-- Verify user exists and is active
IF NOT EXISTS (
    SELECT 1 FROM users
    WHERE id = p_acting_user_id
) THEN
    RAISE EXCEPTION 'User not found or inactive'
        USING ERRCODE = 'XE403';
END IF;
```

**User Data Ownership:**
```sql
-- Always filter by user_id for user-owned resources
SELECT * FROM your_resource
WHERE user_id = p_acting_user_id;

-- Always insert with user_id
INSERT INTO your_resource (user_id, ...)
VALUES (p_acting_user_id, ...);
```

### Authorization Classification Markers

Every SQL function should include a one-line comment immediately above its definition to declare the expected authorization pattern. Supported markers:

```
-- RBAC: requires_actor      -- Acting user id required; function performs user validation
-- RBAC: self_scope          -- Acting user must equal the subject; enforced by callers, function is read-only
-- RBAC: system_global       -- Callable only by trusted global automation; no user context
-- RBAC: exempt_read         -- Read-only helper without sensitive data or permission checks
-- RBAC: needs_review        -- Temporary placeholder until the correct classification is assigned
```

The database linter (`scripts/db_lint.py`) parses these markers. Missing markers produce warnings; inconsistent markers (for example, `requires_actor` without an acting-user parameter) raise errors. Replace `needs_review` with a concrete classification once the function has appropriate authorization enforcement.

## Automated Operations

For automated processes that don't act on behalf of a specific user (background jobs, system tasks, etc.), create dedicated service accounts or use system-level functions with `RBAC: system_global` marker.

### Example Usage

```python
from db_api import dbapi

# System-level operation (no user context)
result = await dbapi.cleanup_expired_sessions()

# User-scoped background job
result = await dbapi.process_user_data(
    acting_user_id=user_id,
    # ... other params
)
```

## Adding Domain Resources

Follow this pattern to add your own resources:

### 1. Create Schema File

`db/schema/300_projects.sql`:
```sql
CREATE TABLE projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT projects_user_id_name_key UNIQUE (user_id, name)
);

CREATE INDEX idx_projects_user_id ON projects(user_id);

-- Update timestamp trigger
CREATE TRIGGER update_projects_updated_at
    BEFORE UPDATE ON projects
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();
```

### 2. Create Function File

`db/func/300_projects.sql`:
```sql
-- RBAC: requires_actor
-- Create project
CREATE OR REPLACE FUNCTION create_project(
    p_acting_user_id UUID,
    p_name TEXT,
    p_description TEXT DEFAULT NULL
)
RETURNS projects
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    new_project projects;
BEGIN
    -- Verify user exists
    IF NOT EXISTS (SELECT 1 FROM users WHERE id = p_acting_user_id) THEN
        RAISE EXCEPTION 'User not found' USING ERRCODE = 'XE403';
    END IF;

    -- Create project
    INSERT INTO projects (user_id, name, description)
    VALUES (p_acting_user_id, p_name, p_description)
    RETURNING * INTO new_project;

    RETURN new_project;
END;
$$;

-- RBAC: requires_actor
-- List user's projects
CREATE OR REPLACE FUNCTION list_user_projects(
    p_acting_user_id UUID
)
RETURNS SETOF projects
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
AS $$
BEGIN
    -- Verify user exists
    IF NOT EXISTS (SELECT 1 FROM users WHERE id = p_acting_user_id) THEN
        RAISE EXCEPTION 'User not found' USING ERRCODE = 'XE403';
    END IF;

    RETURN QUERY
    SELECT * FROM projects
    WHERE user_id = p_acting_user_id
    ORDER BY created_at DESC;
END;
$$;

-- RBAC: requires_actor
-- Get project by ID
CREATE OR REPLACE FUNCTION get_project_by_id(
    p_acting_user_id UUID,
    p_project_id UUID
)
RETURNS projects
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
AS $$
DECLARE
    v_project projects;
BEGIN
    -- Get project and verify ownership
    SELECT * INTO v_project
    FROM projects
    WHERE id = p_project_id
      AND user_id = p_acting_user_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Project not found' USING ERRCODE = 'XE404';
    END IF;

    RETURN v_project;
END;
$$;
```

### 3. Generate API

```bash
make generate-schema
make generate-funcs
make generate-dbapi
```

### 4. Use in REST API

`rest/app/routers/projects.py`:
```python
from fastapi import APIRouter, Depends
from uuid import UUID
from db_api import dbapi
from app.dependencies.auth import get_current_user_id

router = APIRouter(prefix="/projects")

@router.post("/")
async def create_project(
    name: str,
    description: str | None = None,
    user_id: UUID = Depends(get_current_user_id),
):
    project = await dbapi.create_project(
        p_acting_user_id=user_id,
        p_name=name,
        p_description=description,
    )
    return project
```

## Error Codes

Use PostgreSQL error codes consistently:

* `XE400` - Bad Request (invalid input)
* `XE403` - Forbidden (permission denied)
* `XE404` - Not Found
* `XE409` - Conflict (duplicate, constraint violation)

```sql
RAISE EXCEPTION 'Error message' USING ERRCODE = 'XE403';
```

## Database Migrations

### Forward-Only Migrations

Once deployed to production, migrations are **immutable**. Never modify existing migrations.

### Migration Files

Located in `db/migrations/`, named `YYYYMMDDHHMMSS_description.sql`:

```sql
-- Migration: Add projects table
-- Created: 2025-01-15 10:30:00
-- Dependencies: 200_users.sql

BEGIN;

-- Add your changes here
CREATE TABLE projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Update schema tracking
INSERT INTO schema_migrations (version, description)
VALUES ('20250115103000', 'Add projects table');

COMMIT;
```

### Migration Commands

```bash
make migrate-dev           # Apply to development
make migrate-staging       # Apply to staging
make migrate-production    # Apply to production (requires confirmation)
make migration-check       # Verify migrations match schema
```

## Testing

### Unit Tests

Test database functions with real PostgreSQL (Docker):

```python
# tests/unit/db/test_projects.py
import pytest
from db_api import dbapi

async def test_create_project(db, test_user):
    """Test creating a project."""
    project = await dbapi.create_project(
        p_acting_user_id=test_user.id,
        p_name="Test Project",
        p_description="A test project",
    )

    assert project.name == "Test Project"
    assert project.user_id == test_user.id
```

Run tests:
```bash
make test-unit-db
```

## Best Practices

1. **Always use user_id**: Every domain table should have user_id with CASCADE delete
2. **Always check authorization**: Every function should verify user authentication
3. **Use SECURITY DEFINER**: Functions run with elevated privileges, enforce authorization inside
4. **Unique constraints**: Include user_id in unique constraints for user-scoped data
5. **Indexes**: Add indexes on user_id and foreign keys
6. **Error codes**: Use consistent XE* error codes for application handling
7. **Timestamps**: Include created_at/updated_at on domain tables
8. **Audit important operations**: Use audit_log for sensitive actions

## Common Patterns

### Soft Deletes

```sql
ALTER TABLE your_table ADD COLUMN deleted_at TIMESTAMPTZ;

-- Mark as deleted instead of removing
UPDATE your_table
SET deleted_at = NOW()
WHERE id = p_id;

-- Filter out deleted records
SELECT * FROM your_table
WHERE user_id = p_acting_user_id
  AND deleted_at IS NULL;
```

### Status Enums

```sql
CREATE TYPE your_status AS ENUM ('active', 'inactive', 'archived');

ALTER TABLE your_table ADD COLUMN status your_status NOT NULL DEFAULT 'active';
```

### Pagination

```sql
CREATE OR REPLACE FUNCTION list_items_paginated(
    p_acting_user_id UUID,
    p_limit INT DEFAULT 50,
    p_offset INT DEFAULT 0
)
RETURNS SETOF your_table
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
AS $$
BEGIN
    -- User authentication check...

    RETURN QUERY
    SELECT * FROM your_table
    WHERE user_id = p_acting_user_id
    ORDER BY created_at DESC
    LIMIT p_limit
    OFFSET p_offset;
END;
$$;
```

## Architecture Linting

Verify SQL-as-API compliance:

```bash
make lint-all-db-arch      # Check no direct SQL in code
make lint-service-architecture  # Check service boundaries
```

## Resources

* **sql2pyapi**: [GitHub](https://github.com/harmti/sql2pyapi) - SQL function to Python API generator
* **PostgreSQL Functions**: [Official Docs](https://www.postgresql.org/docs/current/plpgsql.html)
* **SECURITY DEFINER**: [Security Documentation](https://www.postgresql.org/docs/current/sql-createfunction.html#SQL-CREATEFUNCTION-SECURITY)
