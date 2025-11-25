# Migration Tests

Database migration system tests.

## Quick Start

```bash
make test-unit-migration        # Unit tests (no DB)
make test-integration-migration # Integration (requires PostgreSQL)
```

## Coverage

**Generator**: Number generation, file validation, baseline modes, schema comparison
**Runner**: Applied/pending migrations, service orchestration, DB reset, API regeneration
**Integration**: Complete workflows, baseline application, change detection

## Examples

```bash
# Specific test
make test-unit-migration PYTEST_ARGS="-k test_get_next_migration_number"

# With coverage
make test-unit-migration PYTEST_ARGS="--cov=scripts/migration"
```

**DB Config**: Uses `MIGRATION_DB_URL` or `TEST_DATABASE_URL`. Tests create temp databases with auto-cleanup.
