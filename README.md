# B2C SaaS Template

A production-ready B2C SaaS starter template with FastAPI, PostgreSQL, and React.

**Status:** Template actively maintained. Database uses forward-only migrations. See [Database README](./db/README.md) for details.

**Note:** This is a consumer-focused (B2C) version derived from a B2B SaaS template, with company/organization concepts removed in favor of user-level permissions.

## Development Principles

* ⚠️ **CLEAN CODE**: Delete ALL legacy/deprecated/old/unused code immediately. Use forward-only migrations for schema changes.
* **No Stub Code in Production**: Use stub/mock/test code only in tests, not in production code (except when absolutely necessary like Clerk authentication)
* **Long-term Focus**: Prioritize robust, maintainable solutions over quick wins
* **Comprehensive Testing**: Write thorough tests, especially integration tests that validate complete use cases rather than isolated functions
* **Simple and Generic Design**: Avoid complex architectures, patterns, or abstractions - simple, direct solutions are preferred
* **Clear Documentation**: Keep comments focused on the current state and rationale, not historical changes or future plans
* **Concise Documentation**: Prefer README files over extensive documentation systems

## Critical Development Rules

**DELETE LEGACY CODE** - If it's old/deprecated/unused, remove it. Use `git rm` to preserve history.

**ALWAYS use Makefile targets** - They handle dependencies, setup environments, and configuration automatically:
- Testing: `make test-*` (no env vars needed - Makefile sets them)
- Linting: `make lint` (comprehensive linting of all components) or `make lint-*` (specific components)
- Setup: `make setup-dev` (complete environment initialization)
- Fixing: `make fix-staged` (auto-fix ruff issues before commit)

**Database Architecture**:
- **NO direct SQL in Python code** - Use only generated `db_api` functions
- SQL functions define the API boundary - all database logic encapsulated
- Python API auto-generated from SQL using `sql2pyapi` tool
- Run `make lint-all-db-arch` to verify compliance
- Automated operations patterns for background jobs and system tasks (see [docs/patterns/system-users.md](docs/patterns/system-users.md))

**Service Architecture**:
- Maintain clear service boundaries between components (rest, portal)
- Run `make lint-service-architecture` to verify no cross-service imports

**Code Standards**:
- No "Phase 2", "TODO: Phase 3" comments - focus on current state
- Import database functions from `db_api.dbapi` only (all generated in single module)

**File Operations**:
- Use `git rm` and `git mv` for deleting and moving files to maintain history

**Testing Requirements**:
- Run appropriate lint before tests: `make lint-rest`, `make lint-tests`
- Integration tests require running database (handled by Makefile)
- Use specific test targets: `make test-unit-db`, `make test-integration-rest`
- **Unit tests should not mock database functions** - use integration tests for database workflows
- Run `make lint-unit-test-db-mocks` to verify no database mocking in unit tests

## Key Features

* **User-Level Permissions**: Simple, direct user ownership and access control
* **SQL-as-API Pattern**: All database logic in SQL functions, auto-generated Python API
* **Forward-Only Migrations**: Production-proven schema evolution
* **Clerk Authentication**: Integrated user authentication with webhook sync
* **Comprehensive Testing**: 3-tier testing strategy (unit/integration/system)
* **Production-Ready Infrastructure**: Terraform configs for GCP deployment
* **Audit Logging**: System-wide audit trail for user operations

## Project Structure

* **`db/`**: PostgreSQL schema and SQL function API layer - [Database README](./db/README.md)
* **`rest/`**: FastAPI backend service - [REST Service README](./rest/README.md)
* **`packages/`**: Internal Python packages
  * **`db_api/`**: Auto-generated database API from SQL functions
  * **`sql2pyapi/`**: Code generation tool for SQL→Python
* **`tests/`**: 3-tier test suite (unit/integration/system)
* **`infra/`**: Terraform infrastructure as code - [Infrastructure README](./infra/README.md)
* **`scripts/`**: Utility scripts for development and deployment
* **`docs/`**: Technical documentation (CI/CD, deployment, patterns)

**Note:** Portal (React frontend) to be added in Phase 3 of template creation.

## Quick Start

**Requirements**: Python 3.12, Docker, PostgreSQL

```bash
# Fast setup with minimal seed data - RESETS DATABASE
make setup-dev-minimal

# Complete setup with full seed data - RESETS DATABASE
make setup-dev-full

# Or environment setup only (no database changes)
make setup-dev
```

This handles:
- Database API generation from SQL
- Virtual environments for each component
- Pre-commit hooks installation
- Default `.env` file creation
- Database reset and seed data generation

**Component-specific setup**: See individual READMEs in `db/`, `rest/`

## Development Workflow

```bash
# Database changes
make generate-schema      # Combine schema files
make generate-funcs       # Combine function files
make generate-dbapi       # Generate Python API
make db-reset-dev         # Reset dev database

# Testing
make test-unit            # All unit tests
make test-unit-db         # Database unit tests
make test-unit-rest       # REST API unit tests
make test-integration     # Integration tests
make test-system          # System tests (Docker)
make test                 # All tests

# Linting
make lint                 # All components
make lint-rest            # REST API only
make lint-architecture    # Architecture rules
make format               # Auto-format code

# Development servers
make run-rest-dev         # REST API (localhost:8000)
docker-compose up         # All services (db, rest)
```

## Core Database Schema

The template includes 4 essential tables:

1. **schema_migrations** - Forward-only migration tracking
2. **function_deployments** - Function version tracking
3. **users** - Clerk authentication integration
4. **audit_log** - System-wide audit trail

## Adding Your Domain Logic

The template provides the user authentication foundation. Add your domain-specific resources by:

1. **Add database table**: Create `db/schema/400_your_resource.sql`
2. **Add SQL functions**: Create `db/func/400_your_resource.sql` with CRUD operations
3. **Generate API**: Run `make generate-dbapi`
4. **Add REST router**: Create `rest/app/routers/your_resource.py`
5. **Add tests**: Create unit and integration tests
6. **Run**: `make test-unit-db`, `make test-integration-rest`

See `db/README.md` for detailed patterns and examples.

## Testing Strategy

**3-Tier Approach:**

1. **Unit Tests** (`tests/unit/`)
   - Mocked dependencies
   - Fast (<1s per test)
   - Database API tests use real PostgreSQL (Docker)
   - Run: `make test-unit-db`, `make test-unit-rest`

2. **Integration Tests** (`tests/integration/`)
   - Real database
   - Mocked external APIs
   - Complete workflows
   - Run: `make test-integration-rest`, `make test-integration-migration`

3. **System Tests** (`tests/system/`)
   - Docker containers
   - Production-like deployment
   - End-to-end validation
   - Run: `make test-system-rest`

**Current Test Coverage**: 101 database tests, 13 REST unit tests, 85 REST integration tests

## Deployment

Infrastructure uses Terraform for GCP deployment:

- **Database**: Cloud SQL (PostgreSQL)
- **API**: Cloud Run
- **Networking**: VPC with Cloud SQL connector
- **Secrets**: Secret Manager
- **CI/CD**: Cloud Build + GitHub Actions

See [Infrastructure README](./infra/README.md) for deployment details.

## Environment Variables

Create `.env` file (auto-created by `make setup-dev`):

```bash
# Database (local development)
POSTGRES_USER=your_user
POSTGRES_PASSWORD=your_password
POSTGRES_DB=your_db
POSTGRES_HOST=localhost
POSTGRES_PORT=5432

# Clerk Authentication
CLERK_SECRET_KEY=sk_test_...
CLERK_PUBLISHABLE_KEY=pk_test_...

# Application
ENVIRONMENT=development
LOG_LEVEL=INFO
```

See `.env.example` for all available options.

## Documentation

- [Database README](./db/README.md) - Schema, functions, SQL-as-API pattern
- [REST API README](./rest/README.md) - FastAPI service, routers, dependencies
- [Infrastructure README](./infra/README.md) - Terraform, GCP deployment
- [Automated Operations Pattern](./docs/patterns/system-users.md) - Background jobs and system tasks
- [Production Setup](./docs/production-setup.md) - Initial production deployment
- [Production Operations](./docs/production-operations.md) - Running in production

## License

[Add your license here]

## Contributing

See [CONTRIBUTING.md](./CONTRIBUTING.md) for guidelines.
