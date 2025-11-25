# REST API Service

This directory contains the FastAPI backend that powers the B2C SaaS template. The service wraps the database layer (`db_api`) and exposes user-centric workflows and authentication.

## Layout

- `app/main.py` – FastAPI application instance and router registration.
- `app/config.py` – Settings loader; reads the project `.env` / `.env.test` files and configures logging.
- `app/db/` – Database helpers that call into the generated `db_api`.
  - `database.py` – Connection pooling utilities.
  - `user_queries.py` – Thin wrappers for user resources.
  - `query_monitor.py` – Shared timing/monitoring helpers used by the query layer.
- `app/schemas/` – Pydantic models shared by the routers.
- `app/dependencies/` – FastAPI dependencies (`auth.py`, `db.py`).
- `app/routers/` – API surface (`user.py`, `clerk_webhooks.py`, and your domain resources).
- `pyproject.toml` – Managed by `uv`; defines runtime and dev dependencies for the service.

## Core Endpoints

All endpoints are mounted under `/api/v1`:

- `/users/*` – User profile and management endpoints.
- `/webhooks/clerk` – Clerk webhook ingestion for user synchronization.
- `/health` – Service health checks.
- Add your domain-specific endpoints here (e.g., `/projects`, `/documents`, etc.)

Every router talks to PostgreSQL exclusively through stored procedures exposed via `db_api`. This keeps application logic thin and pushes invariants into the database.

## Getting Started

1. Generate the database API from the project root (if you have not already):

   ```bash
   make generate-dbapi
   ```

2. Create and sync the REST virtualenv:

   ```bash
   cd rest
   uv venv -p $(uv python find 3.12)
   uv sync
   ```

3. Run the service locally:

   ```bash
   uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

   OpenAPI docs are available at `http://localhost:8000/docs`.

## Testing & Linting

From the repository root:

- `make test-unit-rest` – Unit tests that hit the real database.
- `make test-integration-rest` – Integration suite for the REST layer.
- `make lint-rest` – Ruff lint/format for the service package.

Each target ensures the generated `db_api` is up to date before executing.
