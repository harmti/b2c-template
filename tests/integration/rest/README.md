# REST API Integration Tests

These tests exercise the REST service against a real PostgreSQL instance while keeping external systems mocked. The suite focuses on the core user-centric workflows: user management and Clerk webhooks.

## Running

```bash
make test-integration-rest
```

The Makefile target generates `db_api`, ensures the service virtualenv exists, and then executes pytest with the appropriate environment variables.

## Fixtures

- `app_test_client` – Async FastAPI client backed by the test database.
- `mock_clerk_auth` – Helper to impersonate an authenticated Clerk user.
- `user_factory` – Generates test data via `db_api` functions.
- `db_session_context` – Transactional context manager that rolls back between tests.

## Writing Tests

1. Create the necessary data via factories or `db_api`.
2. Authenticate with `mock_clerk_auth`.
3. Call the REST endpoint using `app_test_client`.
4. Assert on HTTP status, response body, and any side effects (e.g. audit log entries).

Keep tests focused on API behaviour; database invariants are already covered by the database unit suite.
