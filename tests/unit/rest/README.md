# REST Unit Tests

Fast, isolated tests for REST API. All external dependencies mocked.

## Key Files

- `conftest.py`: Mock factories for test objects
- `app/services/test_clerk_service.py`: Clerk service tests
- `app/test_config.py`: Configuration validation tests

## Running Tests

```bash
make test-unit-rest              # All unit tests
make test-unit-rest PYTEST_ARGS="-k test_specific -v"  # Specific test
```

## What We Test

- **Configuration validation**: Environment variable validation and security checks
- **Service logic**: Clerk invitation email service with mocked dependencies
- **Error handling**: Proper error scenarios and edge cases
- **Business logic**: Core logic with mocked dependencies

Execution: < 2 seconds, no database/network required.

## Mock Patterns (conftest.py)

```python
# Database mocks
mock_db_conn                # Async connection mock

# Business objects
mock_user_factory           # User objects
```

## Test Patterns

```python
# Mock testing with pytest
@pytest.mark.asyncio
async def test_with_mocks(mock_db_conn, mock_user_factory):
    user = mock_user_factory.create()
    with patch.object(service, 'external_call') as mock:
        mock.return_value = expected
        result = await business_logic(user)
        mock.assert_called_once()
```
