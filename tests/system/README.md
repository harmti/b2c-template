# System Tests

Production-like Docker container tests for the REST service.

## Structure

- `rest/` – REST API container tests
- `conftest.py` – Shared fixtures (PostgreSQL container, Docker network)

## Quick Start

```bash
make test-system-rest
```

## Key Points

- Runs the published REST container inside Docker
- Exercises user authentication and management flows end to end
- Uses a disposable PostgreSQL instance per test session
- Captures container logs when failures occur
