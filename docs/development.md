# Arqe Development Environment

This document provides instructions for setting up and working with the local development environment for the Arqe project. The project is structured as a `uv` workspace to manage dependencies and local packages effectively.

## Prerequisites

The following tools are required to set up the development environment:

- **Docker & Docker Compose** - For containerizing services, including the database, REST API, and Portal.
- **GNU Make** - For running convenient project commands.
- **`uv` (Python package manager)** - While `uv` is installed and used within the Docker containers for dependency management, having it available locally can be useful for IDE integration or direct local operations. It's not strictly required for the primary Docker-based workflow.
- **Python 3.11+** (Optional, for direct native execution or IDEs) - The REST API service runs on Python 3.11+.
- **Node.js 18+** (Optional, for direct native execution or IDEs) - The Portal frontend uses Node.js.
- **direnv** (optional) - For automatically loading environment variables.

## Project Structure & `uv` Workspaces

This project is managed as a **`uv` workspace**.
- The **workspace root** is the top-level directory of the project, defined by the main `/pyproject.toml` file.
- **Workspace members** (currently `rest` and `packages/db_api`) are individual Python packages, each with their own `pyproject.toml` file, that are part of the larger workspace.
- This setup allows the `rest` service to directly depend on and use `packages/db_api` as a local, editable dependency, which `uv` manages.
- Dependency installation and environment setup for the services (especially `rest`) are handled by `uv sync` within the Docker build process.

## Setting Up the Environment

### 1. Clone the Repository

```bash
git clone <repository-url>
cd arqe
```

### 2. Environment Variables (`.env` file)

The project uses environment variables for configuration, loaded from an `.env` file in the project root.

1.  **Copy the example file** to create your local configuration:
    ```bash
    cp .env.example .env
    ```

2.  **Edit `.env`** to set the appropriate values for your environment. This file is gitignored. Key variables include:

    *   `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`: Credentials used by the PostgreSQL container (`db` service) to initialize the database. These are also used by the REST API when running natively to construct its database URL.
    *   `POSTGRES_HOST`: Hostname for the database. For native REST API development (when the DB is in Docker), this should be `localhost` or `127.0.0.1`. (Defaults to `localhost` in `rest/app/config.py` if not set).
    *   `POSTGRES_PORT`: Port for the database. For native REST API development, this is the host port mapped to the DB container (e.g., `5432`). This is also used to expose the DB container's port.
    *   `CLERK_SECRET_KEY`: Clerk authentication backend secret key, used by the REST API.
    *   `CLERK_PUBLISHABLE_KEY`: Clerk authentication frontend publishable key, used by the Portal.
    *   `DATABASE_URL` (Optional in `.env`):
        *   This variable is **primarily for native REST API development only** (e.g., when running `make run-rest-dev`). If set, it should point to the locally accessible database (e.g., `postgresql://arqeuser:arqepwd@localhost:5432/arqedb`).
        *   The **containerized REST service** gets its `DATABASE_URL` (pointing to the `db` service name, e.g., `postgresql://arqeuser:arqepwd@db:5432/arqedb`) directly from an environment variable set in the `compose.yaml` file, which in turn uses the `POSTGRES_*` variables from your `.env` file for its construction. The `rest/app/config.py` file will prioritize an existing `DATABASE_URL` (like the one from `compose.yaml`) before trying to construct one from `POSTGRES_*` parts.

### 3. Initial Setup (for local tooling, if needed)

If you intend to run parts of the application natively (outside Docker) or want full IDE integration for local Python/Node environments, you can run:

```bash
make setup-dev
```

This typically:
- Sets up a Python virtual environment for the `rest` service locally using `uv`.
- Installs `rest` service dependencies locally using `uv sync`.
- Installs Portal dependencies using `npm ci`.

**Note:** For the primary development workflow using Docker, this `make setup-dev` step is less critical for running the application itself, as dependencies are managed within the Docker images.

## Development Workflow

The primary and recommended way to run the full development environment is using Docker Compose, which leverages the `uv` workspace setup.

### Starting the Full Development Environment (Containerized)

This is the most consistent method for development:

```bash
make dev-container
```
or directly with Docker Compose:
```bash
docker compose up -d --build
```

This command will:
- Build the Docker images for all services (`rest`, `portal`, `db` if not already built or if Dockerfiles/contexts changed).
  - The `rest` service image build uses `uv sync` from the workspace root (`/app` in the container) to install dependencies, including the local `packages/db_api`.
- Start all services in containers.
- The `rest` and `portal` services are configured for hot-reloading. Changes made to your local `./rest` or `./packages/db_api` source code should be reflected in the running containers due to volume mounts.

### Development Modes (via Makefile)

The `Makefile` provides several targets:

*   **`make` / `make all`**: Generates DB schema, functions, and the Python DB API (`dbapi.py`).
*   **`make setup-dev`**: Performs initial local setup (Python venv, installs, `.env`).

1.  **`make dev-container` (Recommended Primary Mode):**
    *   Runs all services (database, REST API, Portal) in Docker containers using `compose.yaml`.
    *   Ensures a consistent environment and leverages the `uv` workspace for the REST API.

2.  **`make dev` (Traditional Mode):**
    *   Runs the REST API and Portal directly on your host machine.
    *   Starts the database (`db` service) in a Docker container.
    *   Requires local setup via `make setup-dev` to be completed.
    *   The REST API will use the `POSTGRES_*` variables from your `.env` file (via `rest/app/config.py`) to connect to the Dockerized database at `localhost:PORT`.

3.  **`make dev-hybrid`:**
    *   Runs the database and REST API in Docker containers.
    *   Runs the Portal directly on your host machine.
    *   Useful if you are actively developing the Portal and want fast frontend rebuilds, while keeping the backend containerized.

### Viewing Logs

To view logs from all running containers:

```bash
make logs
```
Or for a specific service (e.g., `rest`):
```bash
docker compose logs -f rest
```

### Starting Components Individually

- **Database only:** `docker compose up -d db`
- **REST API only (native execution):**
  - Ensure the database is running (e.g., `docker compose up -d db`).
  - Ensure your `.env` file is correctly configured for native database access (`POSTGRES_USER`, `POSTGRES_PASSWORD`, etc.).
  - `make run-rest-dev` (This target should handle setting `PYTHONPATH` correctly for `db_api`).
- **Portal only (native execution):** `make dev-portal`

### Accessing the Services

- **Database**: PostgreSQL running on `localhost:<POSTGRES_PORT_FROM_ENV>` (e.g., `localhost:5432`).
- **REST API**: `http://localhost:8000` (API docs at `http://localhost:8000/docs`).
- **Portal**: `http://localhost:3000`.

## Database Management

### Schema Changes

When making database schema changes:

1.  Add or modify the SQL files in `db/schema/` and/or `db/func/`.
2.  Reset the development database with the new schema:

```bash
make db-reset
```

This will:
- Stop and remove the current database container and its volume.
- Recreate the database container.
- Apply the latest schema and functions.
- Generate the updated DB API via `make dbapi`.

### Working with the Database API (`db_api`)

The `packages/db_api` is a local Python package, part of the `uv` workspace.
- When the `rest` service is built for Docker, `db_api` is installed as an editable dependency.
- If you make changes to SQL functions that affect the `db_api` layer:
    1. Run `make schema funcs dbapi` (or just `make dbapi` if only functions changed and not the schema itself) to regenerate the `packages/db_api` Python code.
    2. If the `rest` service container is running, Uvicorn's hot reload (if it watches dependency changes) or a restart of the `rest` container (`docker compose restart rest`) might be needed to pick up changes in `db_api`.

## Testing

For running tests:

*   **Database API tests:** `make test-db`. Tests the generated Python DB API against a temporary PostgreSQL container.
*   **REST API Integration tests:** `make test-rest`. Tests REST API endpoints against a DB container, requires generated `db_api`.
*   **System tests:** `make test-system`. Runs tests against the production REST API Docker image and a PostgreSQL container managed by `testcontainers`. Requires Docker.
*   **Portal tests:** `cd portal && npm test`
*   **All tests:** `make test`

## Code Quality & Linting

### Python (Centralized ruff)

All Python components use a **centralized ruff configuration** in the workspace root `pyproject.toml`:

```bash
# Lint/format specific components
make lint-rest format-rest     # REST API
make lint-tests format-tests   # Test files

# Lint/format all Python
make lint format

# Manual ruff (via uv)
uv run ruff check rest/ --fix
uv run ruff format tests/
```

**Pre-commit hooks** auto-run ruff on all Python files (install with `make setup-hooks`).

**Adding new Python components:**
1. Add Makefile targets following the template in `Makefile`
2. Update main `lint`/`format` targets
3. Component `pyproject.toml` needs no `[tool.ruff]` section - uses workspace config

### Portal (npm-based)
```bash
make lint-portal format-portal
```

### Building Production Image Locally
*   **Build REST API Production Image:** `make build-rest-image`. Builds the image defined in `rest/Dockerfile` using the project root as context, tagging it `arqe-rest-prod:latest`.

## Docker Compose Configuration

The main Docker Compose configuration is in `compose.yaml` at the project root.
- The `build: context:` for services like `rest` is now the project root (`.`) to support `uv` workspace builds.
- `Dockerfile.dev` files are referenced from the project root (e.g., `rest/Dockerfile.dev`).
- Volume mounts are configured to map local source code (e.g., `./rest`, `./packages`) into the appropriate paths within the container's workspace structure (e.g., `/app/rest`, `/app/packages`).

The production Docker image for the REST service is defined separately in `rest/Dockerfile`. This image is used for system tests and deployment. It builds the service using the `uv` workspace and generates necessary artifacts like `dbapi.py` internally.

To view the status of running containers:
```bash
docker compose ps
```

To stop all containers:
```bash
docker compose down
```
To remove orphan containers (e.g., from previous configurations):
```bash
docker compose down --remove-orphans
```

## Common Issues

### Database Reset Required
If you encounter errors regarding missing tables or functions, the database schema likely needs to be updated:
```bash
make db-reset
```

### Connection Issues
If services can't connect to the database:
- Ensure the `db` Docker container is running (`docker compose ps`).
- **For containerized `rest` service:** The `DATABASE_URL` is set by `compose.yaml` using `POSTGRES_*` from `.env` and points to the `db` service name.
- **For native `rest` service (`make run-rest-dev`):** Ensure `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_PORT` are correctly set in `.env` so `rest/app/config.py` can build the connection string to `localhost`.
- Ensure the database port (e.g., 5432 on host) isn't being used by another application.
