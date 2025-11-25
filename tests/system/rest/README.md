# REST API System Tests

Production Docker container tests. Real HTTP requests to containerized API.

## Setup

**Containers**: `arqe-rest-prod:latest` API + PostgreSQL
**Network**: Isolated Docker bridge network
**Auth**: Mock Clerk via `MOCK_CLERK_AUTH=true`

## Key Fixtures

- `rest_api_service`: Running API container URL
- `async_http_client`: HTTP client for API requests
- `postgres_db`: PostgreSQL with schema loaded
- `create_mock_user_claims_header()`: Auth header helper

## Mock Authentication

```python
from tests.system.rest.auth_helpers import create_mock_user_claims_header

# Create auth header
auth_header = create_mock_user_claims_header(
    user_id="test_123",
    first_name="Test",
    email_address="test@example.com"
)

# Use in request
response = await async_http_client.get(url, headers=auth_header)
```

Uses `X-Test-Auth-User-Claims-Json` header when `MOCK_CLERK_AUTH=true`.

## Writing Tests

```python
@pytest.mark.asyncio
async def test_api_endpoint(rest_api_service: str, async_http_client: httpx.AsyncClient):
    # Unauthenticated
    response = await async_http_client.get(f"{rest_api_service}/api/v1/protected")
    assert response.status_code == 401

    # Authenticated
    auth = create_mock_user_claims_header(user_id="test_123")
    response = await async_http_client.get(f"{rest_api_service}/api/v1/protected", headers=auth)
    assert response.status_code == 200
```

## Running Tests

```bash
make test-system-rest
```

**Failed tests**: Container logs auto-captured via `pytest_runtest_makereport` hook
