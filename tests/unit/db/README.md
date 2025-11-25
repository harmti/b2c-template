# Database Unit Tests

Tests for generated database API (`packages/db_api/db_api/dbapi.py`). Uses PostgreSQL Docker container with loaded schema/functions.

## Quick Start

```bash
make test-db
```

## Key Fixtures

- `db_conn_async`: Async database connection with schema loaded
- `postgres_container`: Docker PostgreSQL (session-scoped, auto-started)

## Writing Tests

```python
@pytest.mark.asyncio
async def test_example(db_conn_async):
    # Arrange
    user_data = generate_test_user_data()  # From utils.py
    user = await dbapi.create_user(db_conn_async, **user_data)

    # Act & Assert
    result = await dbapi.get_user_by_id(db_conn_async, user.id)
    assert result.id == user.id
```

## Error Testing

```python
with pytest.raises(psycopg.InternalError) as excinfo:
    await dbapi.get_company_by_id(db_conn_async, fake_id, user_id)
assert excinfo.value.sqlstate == "XE404"  # Custom error codes
```

## Test Coverage

- **Happy path**: CRUD operations
- **Permissions**: RBAC validation (XE403)
- **Not found**: Missing entities (XE404)
- **Constraints**: Unique/FK violations (23505/23503)
- **Validation**: Invalid inputs (XE400)

## Notes

- Tests use only `dbapi` functions, never raw SQL
- Helper functions in `utils.py` for test data generation
- `assert_timestamps` helper validates datetime fields
- Docker required for PostgreSQL container
