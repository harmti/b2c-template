# Conditionally load .env file if it exists
ENV_FILE := .env
ifneq ($(wildcard $(ENV_FILE)),)
    ifeq ($(MAKELEVEL),0)
        $(info Sourcing .env file into Makefile environment)
    endif
    include $(ENV_FILE)
    # export $(shell sed 's/=.*//' $(ENV_FILE) | grep -v '^#') # Commented out/Removed
endif

# =============================================================================
# ENVIRONMENT SETUP STRATEGY
# =============================================================================
# This project uses multiple isolated environments:
#
# 1. ROOT LEVEL (project root):
#    - Uses uv for cross-project linting/formatting and package management
#    - Creates .venv when running uv commands (uv creates .venv automatically)
#    - Tools run via uv run (which uses the .venv)
#
# 2. COMPONENT LEVEL (rest/, tests/unit/db/):
#    - Each has its own .venv with component-specific runtime dependencies
#    - Activated when running that component's services or tests
# =============================================================================

# Set the default target for 'make' command
.DEFAULT_GOAL := help

# Define the output file
SCHEMA_OUT = db/generated/schema.sql
FUNCS_OUT = db/generated/funcs.sql
DBAPI_OUT = packages/db_api/db_api/dbapi.py
PORTAL_DIR = portal
PORTAL_NODE_MODULES = $(PORTAL_DIR)/node_modules

# Find all SQL source files in the schema directory
SCHEMA_SOURCES = $(wildcard db/schema/*.sql)
FUNCS_SOURCES = $(wildcard db/func/*.sql)

# Package source and build directories
DBAPI_PKG_DIR = packages/db_api
DBAPI_PYPROJECT = $(DBAPI_PKG_DIR)/pyproject.toml
DBAPI_DIST_DIR = $(DBAPI_PKG_DIR)/dist
DBAPI_TIMESTAMP = $(DBAPI_PKG_DIR)/.last_build

# Cloud SQL staging configuration - parsed from STAGING_DB_URL
# Check if STAGING_DB_URL contains Cloud SQL format (host=/cloudsql/)
IS_STAGING_CLOUDSQL = $(shell echo "$(STAGING_DB_URL)" | grep -q "host=/cloudsql/" && echo "true" || echo "false")

# Parse Cloud SQL connection details from STAGING_DB_URL
STAGING_CLOUDSQL_INSTANCE = $(shell echo "$(STAGING_DB_URL)" | sed -n 's/.*host=\/cloudsql\/.*:\([^?]*\).*/\1/p')
STAGING_CLOUDSQL_PROJECT = $(shell echo "$(STAGING_DB_URL)" | sed -n 's/.*host=\/cloudsql\/\([^:]*\):.*/\1/p')
STAGING_CLOUDSQL_USER = $(shell echo "$(STAGING_DB_URL)" | sed -n 's/postgresql:\/\/\([^:]*\):.*/\1/p')
STAGING_CLOUDSQL_DB = $(shell echo "$(STAGING_DB_URL)" | sed -n 's/.*@\/\([^?]*\).*/\1/p')

# REST image tracking
REST_SOURCES = $(shell find rest -name "*.py" -o -name "*.toml" -o -name "Dockerfile*" 2>/dev/null || true)
REST_IMAGE_TIMESTAMP = rest/.image-timestamp

# Test directories and files
TEST_DB_DIR = tests/unit/db
TEST_DB_PYPROJECT = $(TEST_DB_DIR)/pyproject.toml
TEST_DB_VENV = $(TEST_DB_DIR)/.venv
REST_DIR = rest
REST_VENV = $(REST_DIR)/.venv

# Function to check if source files are newer than target
define needs_rebuild
	@if [ ! -e "$(2)" ]; then \
		echo "Target doesn't exist, rebuilding..."; \
		true; \
	elif [ -n "$$(find $(1) -newer $(2) 2>/dev/null)" ]; then \
		echo "Sources newer than target, rebuilding..."; \
		true; \
	else \
		echo "No rebuild needed."; \
		false; \
	fi
endef

# Define the main target: the concatenated schema file
$(SCHEMA_OUT): $(SCHEMA_SOURCES)
	@echo "Generating combined schema..."
	@mkdir -p $(dir $@) # Ensure the output directory exists
	@cat $(sort $(SCHEMA_SOURCES)) > $@
	@echo "Successfully generated $(SCHEMA_OUT)"

# Define the target for concatenated function files
$(FUNCS_OUT): $(FUNCS_SOURCES)
	@echo "Generating combined functions..."
	@mkdir -p $(dir $@) # Ensure the output directory exists
	@cat $(sort $(FUNCS_SOURCES)) > $@
	@echo "Successfully generated $(FUNCS_OUT)"

# Define the target for generating the Python database API
$(DBAPI_OUT): $(FUNCS_OUT) $(SCHEMA_OUT)
	@echo "Generating Python database API..."
	@mkdir -p $(dir $@) # Ensure the output directory exists
	sql2pyapi $(FUNCS_OUT) $(DBAPI_OUT) --schema-file $(SCHEMA_OUT)
	@echo "Successfully generated $(DBAPI_OUT)"

# Target to build the db_api package distributables (wheel, sdist)
$(DBAPI_TIMESTAMP): $(DBAPI_OUT) $(DBAPI_PYPROJECT)
	@echo "Checking if db_api needs rebuilding..."
	@if [ ! -e "$(DBAPI_TIMESTAMP)" ] || [ -n "$$(find $(DBAPI_OUT) $(DBAPI_PYPROJECT) -newer $(DBAPI_TIMESTAMP) 2>/dev/null)" ]; then \
		echo "Building db_api package distributables..."; \
		uv build --out-dir $(DBAPI_DIST_DIR) $(DBAPI_PKG_DIR); \
		touch $(DBAPI_TIMESTAMP); \
		echo "db_api package built in $(DBAPI_DIST_DIR)"; \
	else \
		echo "db_api package is up to date."; \
	fi

# Phony target for easy generation
.PHONY: generate-schema generate-funcs generate-dbapi
generate-schema: $(SCHEMA_OUT) ## Generate combined SQL schema file
generate-funcs: $(FUNCS_OUT) ## Generate combined SQL functions file
generate-dbapi: $(DBAPI_OUT) ## Generate Python database API

# Build target that calls the timestamp check
.PHONY: build-db-api
build-db-api: generate-dbapi $(DBAPI_TIMESTAMP) ## Build db_api package distributables

# Internal helper to install db_api into a specific venv
# Usage: $(MAKE) _install-dbapi-to-venv VENV_DIR=/path/to/.venv
.PHONY: _install-dbapi-to-venv
_install-dbapi-to-venv:
	@echo "Installing db_api package into virtual environment: $(VENV_DIR)..."
	@if [ -z "$(VENV_DIR)" ]; then \
		echo "Error: VENV_DIR must be set." >&2; \
		exit 1; \
	fi
	@if [ ! -d "$(VENV_DIR)" ]; then \
		echo "Error: Virtual environment not found at $(VENV_DIR)." >&2; \
		exit 1; \
	fi
	@uv pip install -e $(DBAPI_PKG_DIR) --python $(VENV_DIR)/bin/python
	@echo "db_api package installed successfully in $(VENV_DIR)."

# Force reinstall db_api (used when changes are detected)
.PHONY: _force-reinstall-dbapi-to-venv
_force-reinstall-dbapi-to-venv:
	@echo "Force reinstalling db_api package into virtual environment: $(VENV_DIR)..."
	@if [ -z "$(VENV_DIR)" ]; then \
		echo "Error: VENV_DIR must be set." >&2; \
		exit 1; \
	fi
	@if [ ! -d "$(VENV_DIR)" ]; then \
		echo "Error: Virtual environment not found at $(VENV_DIR)." >&2; \
		exit 1; \
	fi
	@# Clear UV cache for db_api to ensure fresh install
	@uv cache clean db-api 2>/dev/null || true
	@# Force reinstall to ensure we get the latest version
	@uv pip uninstall db-api --python $(VENV_DIR)/bin/python -y 2>/dev/null || true
	@uv pip install -e $(DBAPI_PKG_DIR) --python $(VENV_DIR)/bin/python --force-reinstall
	@echo "db_api package force reinstalled successfully in $(VENV_DIR)."

# Install db_api package in editable mode
.PHONY: install-db-api
install-db-api: $(DBAPI_TIMESTAMP) ## Install db_api package in editable mode
	@echo "Installing db_api package in editable mode..."
	pip install -e "$(DBAPI_PKG_DIR)"


# --- Testing Targets ---

# =============================================================================
# UNIT TESTS
# =============================================================================

# Database Unit Tests
.PHONY: test-unit-db
test-unit-db: $(TEST_DB_VENV)/pyvenv.cfg $(SCHEMA_OUT) $(FUNCS_OUT) $(DBAPI_OUT) ## Run database unit tests
	@echo "Running database unit tests..."
	@echo "Tip: Use PYTEST_ARGS for custom args, e.g., 'make test-unit-db PYTEST_ARGS=\"-v -k test_name\"'"
	@echo "Checking Docker daemon status..."
	@docker info > /dev/null 2>&1 || (echo "Error: Docker daemon is not running or accessible." && exit 1)
	@echo "Docker daemon is running."
	@echo "Running pytest in $(TEST_DB_DIR)..."
	@# Run all tests with reasonable fail limit. Smoke tests (test_000_smoke.py) run first due to naming
	@# and will catch fundamental SQL issues early, stopping after 5 failures to avoid noise
	@cd $(TEST_DB_DIR) && PYTHONPATH="$(CURDIR):$${PYTHONPATH}" MAKEFILE_RUNNING=true uv run pytest -v --maxfail=5 --durations-min=0.1 $(PYTEST_ARGS)

# REST API Unit Tests
.PHONY: test-unit-rest
test-unit-rest: prepare-test-rest-env lint-rest lint-architecture ## Run REST API unit tests with architecture checks
	@echo "Running REST API Unit Tests..."
	@echo "Tip: Use PYTEST_ARGS to pass additional arguments, e.g., 'make test-unit-rest PYTEST_ARGS=\"-v -k test_name\"'"
	@cd rest && uv sync --quiet
	@echo "Running tests..."
	@cd rest && PYTHONPATH="$(CURDIR):$(CURDIR)/rest:$(CURDIR)/packages/db_api:$(PYTHONPATH)" TESTING=true MAKEFILE_RUNNING=true uv run pytest -v --durations=5 --durations-min=0.1 $(PYTEST_ARGS) ../tests/unit/rest

# Migration Unit Tests
.PHONY: test-unit-migration
test-unit-migration: prepare-test-rest-env ## Run migration system unit tests
	@echo "Running migration unit tests..."
	@cd rest && PYTHONPATH="$(CURDIR):$(CURDIR)/scripts:$(PYTHONPATH)" MAKEFILE_RUNNING=true uv run pytest -v --durations=5 --durations-min=0.1 $(PYTEST_ARGS) ../tests/unit/migration

# All Unit Tests
.PHONY: test-unit
test-unit: test-unit-db test-unit-rest test-unit-migration test-unit-terraform ## Run all unit tests
	@echo "All unit tests passed!"

# =============================================================================
# INTEGRATION TESTS
# =============================================================================

# REST API Integration Tests
.PHONY: test-integration-rest
test-integration-rest: prepare-test-rest-env ## Run REST API integration tests
	@echo "Running REST API integration tests..."
	@echo "Tip: Use PYTEST_ARGS to pass additional arguments, e.g., 'make test-integration-rest PYTEST_ARGS=\"-k test_name\"'"
	@cd $(REST_DIR) && PYTHONPATH="$(CURDIR):$(CURDIR)/rest:$(CURDIR)/packages/db_api:$(PYTHONPATH)" TESTING=true MAKEFILE_RUNNING=true uv run pytest -s -vv --durations=5 $(PYTEST_ARGS) ../tests/integration/rest --color=yes

# Migration Integration Tests
.PHONY: test-integration-migration
test-integration-migration: prepare-test-rest-env ## Run migration system integration tests with real PostgreSQL
	@echo "Running migration integration tests..."
	@echo "These tests require PostgreSQL to be accessible"
	@cd rest && PYTHONPATH="$(CURDIR):$(CURDIR)/scripts:$(PYTHONPATH)" MAKEFILE_RUNNING=true TEST_DATABASE_URL="$(MIGRATION_DB_URL)" uv run pytest -v $(PYTEST_ARGS) ../tests/integration/migration

# All Integration Tests
.PHONY: test-integration
test-integration: test-integration-rest test-integration-migration ## Run all integration tests
	@echo "All integration tests passed!"

# =============================================================================
# SYSTEM TESTS
# =============================================================================

# REST System Tests preparation
.PHONY: prepare-test-system-rest-env
prepare-test-system-rest-env: build-db-api
	@echo "Preparing REST system test environment..."
	@cd tests/system/rest && uv venv && uv sync --quiet
	@# Always force reinstall db_api when dbapi.py has changed
	@if [ -f "$(DBAPI_OUT)" ] && [ -f "tests/system/rest/.venv/.db_api_checksum" ]; then \
		NEW_CHECKSUM=$$(md5sum $(DBAPI_OUT) | cut -d' ' -f1); \
		OLD_CHECKSUM=$$(cat tests/system/rest/.venv/.db_api_checksum 2>/dev/null || echo ""); \
		if [ "$$NEW_CHECKSUM" != "$$OLD_CHECKSUM" ]; then \
			echo "Detected db_api changes (checksum mismatch), forcing reinstall..."; \
			$(MAKE) _force-reinstall-dbapi-to-venv VENV_DIR=tests/system/rest/.venv; \
			echo "$$NEW_CHECKSUM" > tests/system/rest/.venv/.db_api_checksum; \
		else \
			$(MAKE) _install-dbapi-to-venv VENV_DIR=tests/system/rest/.venv; \
		fi; \
	else \
		$(MAKE) _install-dbapi-to-venv VENV_DIR=tests/system/rest/.venv; \
		if [ -f "$(DBAPI_OUT)" ]; then \
			md5sum $(DBAPI_OUT) | cut -d' ' -f1 > tests/system/rest/.venv/.db_api_checksum; \
		fi; \
	fi

# Force refresh test environment (for dependency issues)
.PHONY: refresh-test-system-rest-env
refresh-test-system-rest-env: build-db-api
	@echo "Force refreshing REST system test environment..."
	@rm -rf tests/system/rest/.venv
	@$(MAKE) prepare-test-system-rest-env

# REST System Tests
.PHONY: test-system-rest
test-system-rest: prepare-test-system-rest-env $(REST_IMAGE_TIMESTAMP) ## Run REST API system tests
	@echo "Running REST API System Tests (tests in tests/system/rest/)..."
	@echo "Ensure Docker daemon is running and accessible."
	@docker info > /dev/null 2>&1 || (echo "Error: Docker daemon is not running or accessible." && exit 1)
	@echo "Running pytest for REST system tests..."
	@cd tests/system/rest && MAKEFILE_RUNNING=true uv run pytest -v --durations=10 $(PYTEST_ARGS)
	@echo "REST API System Tests complete."

# All System Tests
.PHONY: test-system
test-system: test-system-rest ## Run all system tests
	@echo "All system tests complete."

# =============================================================================
# ALL TESTS
# =============================================================================

# Run all tests
.PHONY: test
test: test-unit test-integration test-system ## Run all tests
	@echo "All tests passed!"

# =============================================================================
# TEST TIMING UTILITIES
# =============================================================================
# Comprehensive timing of all test suites for performance analysis.
# Shows individual timing for each test suite across unit, integration, and system tests.
#
# Usage: make time-test-suites
#
# Features:
#   - Times each test suite individually
#   - Groups by test type (unit/integration/system)
#   - Shows pass/fail status with timing
#   - Helps identify slow test suites
#
# To see slowest tests within a specific suite, run:
#   make test-unit-rest PYTEST_ARGS="--durations=10"

# Time all individual test suites
.PHONY: time-test-suites
time-test-suites: ## Time all individual test suites
	@echo "🚀 Timing all test suites individually..."
	@echo "=============================================="
	@echo "UNIT TEST SUITES:"
	@echo "=============================================="
	@for suite in test-unit-db test-unit-rest; do \
		if $(MAKE) -n $$suite >/dev/null 2>&1; then \
			printf "⏱️  %-30s " "$$suite"; \
			start=$$(date +%s.%N); \
			$(MAKE) $$suite PYTEST_ARGS="--tb=no -q" > /dev/null 2>&1; \
			exit_code=$$?; \
			end=$$(date +%s.%N); \
			time=$$(echo "$$end - $$start" | bc -l); \
			if [ $$exit_code -eq 0 ]; then \
				printf "%8.2fs ✅\n" "$$time"; \
			else \
				printf "%8.2fs ❌\n" "$$time"; \
			fi; \
		fi; \
	done
	@echo "=============================================="
	@echo "INTEGRATION TEST SUITES:"
	@echo "=============================================="
	@for suite in test-integration-rest test-integration-migration; do \
		if $(MAKE) -n $$suite >/dev/null 2>&1; then \
			printf "⏱️  %-30s " "$$suite"; \
			start=$$(date +%s.%N); \
			$(MAKE) $$suite PYTEST_ARGS="--tb=no -q" > /dev/null 2>&1; \
			exit_code=$$?; \
			end=$$(date +%s.%N); \
			time=$$(echo "$$end - $$start" | bc -l); \
			if [ $$exit_code -eq 0 ]; then \
				printf "%8.2fs ✅\n" "$$time"; \
			else \
				printf "%8.2fs ❌\n" "$$time"; \
			fi; \
		fi; \
	done
	@echo "=============================================="
	@echo "SYSTEM TEST SUITES:"
	@echo "=============================================="
	@for suite in test-system-rest; do \
		if $(MAKE) -n $$suite >/dev/null 2>&1; then \
			printf "⏱️  %-30s " "$$suite"; \
			start=$$(date +%s.%N); \
			$(MAKE) $$suite PYTEST_ARGS="--tb=no -q" > /dev/null 2>&1; \
			exit_code=$$?; \
			end=$$(date +%s.%N); \
			time=$$(echo "$$end - $$start" | bc -l); \
			if [ $$exit_code -eq 0 ]; then \
				printf "%8.2fs ✅\n" "$$time"; \
			else \
				printf "%8.2fs ❌\n" "$$time"; \
			fi; \
		fi; \
	done
	@echo "=============================================="

# =============================================================================
# TEST ENVIRONMENT SETUP
# =============================================================================

$(TEST_DB_VENV)/pyvenv.cfg: $(TEST_DB_PYPROJECT) $(CURDIR)/.python-version
	@echo "Setting up Test DB virtual environment in $(TEST_DB_VENV)..."
	@echo "Ensuring Python 3.12 toolchain is available via uv for $(TEST_DB_DIR)..."
	@echo "Ensuring Python 3.12 is available via uv python install 3.12... (using $(shell which uv) version $(shell uv --version))"
	@uv python install --verbose --preview 3.12
	@PYTHON312_PATH=$$(uv python find 3.12) && echo "Attempting to create venv with Python path: $$PYTHON312_PATH"
	@cd $(TEST_DB_DIR) && uv venv -p $$(uv python find 3.12)
	@echo "Syncing dependencies in $(TEST_DB_DIR) within activated venv..."
	@cd $(TEST_DB_DIR) && \
		echo "Activating venv: $(CURDIR)/$(TEST_DB_DIR)/.venv/bin/activate" && \
		. .venv/bin/activate && \
		echo "Running uv sync (uv path: $$(which uv), python path: $$(which python))" && \
		uv sync --quiet && \
		echo "Deactivating venv" && \
		deactivate || (echo "Sync or activation failed"; false)
	@echo "Test DB virtual environment set up successfully."

# --- Development Run Targets ---
# Run REST API development server
.PHONY: run-rest-dev
run-rest-dev: prepare-rest-dev-env ensure-env ## Start REST API development server
	@echo "Starting REST API for development..."
	@echo "Project root: $(CURDIR)"
	@echo "Using REST virtual environment with installed db_api package"
	@echo "Access at http://localhost:8000 or http://0.0.0.0:8000"
	@echo "Interactive docs at http://localhost:8000/docs"
	@echo "Press CTRL+C to stop."
	@cd $(REST_DIR) && uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Portal setup with timestamp tracking
$(PORTAL_SETUP_TIMESTAMP): $(PORTAL_SOURCES)
	@echo "Setting up Portal dependencies (npm ci)..."
	@cd $(PORTAL_DIR) && npm ci
	@touch $(PORTAL_SETUP_TIMESTAMP)
	@echo "Portal dependencies installed successfully."

# Run Portal development server
# Run database and REST in containers, Portal directly
.PHONY: dev-hybrid
dev-hybrid: ## Start database and REST in containers, Portal directly
	@echo "Starting database and REST in containers, Portal directly..."
	docker compose up -d db rest
	@echo "Waiting for services to be ready..."
	sleep 5
	$(MAKE) dev-portal
	@echo "Hybrid setup running. Access the portal at http://localhost:3000 and the API at http://localhost:8000"

# View logs from all containers
.PHONY: logs
logs: ## Show logs from all containers
	@echo "Showing logs from all containers (press Ctrl+C to exit)..."
	docker compose logs -f

# --- Development Setup Targets ---

# Check if db_api is installed and install if needed
.PHONY: ensure-db-api
ensure-db-api: $(DBAPI_TIMESTAMP) ## Ensure db_api package is installed
	@echo "Checking if db_api is installed..."
	@if ! python -c "import db_api" &>/dev/null; then \
		$(MAKE) install-db-api; \
	else \
		echo "db_api package already installed."; \
	fi

# Prepare REST development environment with automatic db_api update detection
.PHONY: prepare-rest-dev-env
prepare-rest-dev-env: build-db-api
	@echo "Preparing REST development environment..."
	@cd $(REST_DIR) && uv venv -p $$(uv python find 3.12) && uv sync --quiet
	@# Check if db_api needs to be updated by comparing timestamps or forcing sync
	@if [ -f "$(DBAPI_OUT)" ] && [ -f "$(REST_VENV)/.db_api_checksum" ]; then \
		NEW_CHECKSUM=$$(md5sum $(DBAPI_OUT) | cut -d' ' -f1); \
		OLD_CHECKSUM=$$(cat $(REST_VENV)/.db_api_checksum 2>/dev/null || echo ""); \
		if [ "$$NEW_CHECKSUM" != "$$OLD_CHECKSUM" ]; then \
			echo "Detected db_api changes, forcing uv sync..."; \
			cd $(REST_DIR) && uv sync --reinstall-package db_api --quiet; \
			echo "$$NEW_CHECKSUM" > $(REST_VENV)/.db_api_checksum; \
		fi; \
	else \
		echo "First time setup or no checksum found, syncing..."; \
		cd $(REST_DIR) && uv sync --quiet; \
		if [ -f "$(DBAPI_OUT)" ]; then \
			md5sum $(DBAPI_OUT) | cut -d' ' -f1 > $(REST_VENV)/.db_api_checksum; \
		fi; \
	fi

# Check if REST environment is set up and set it up if needed
.PHONY: ensure-rest-env
ensure-rest-env: $(REST_VENV)/pyvenv.cfg ## Ensure REST environment is set up
	@echo "REST environment already set up."

$(REST_VENV)/pyvenv.cfg: $(REST_DIR)/pyproject.toml $(CURDIR)/.python-version
	@echo "Setting up REST virtual environment in $(REST_VENV)..."
	@echo "Ensuring Python 3.12 toolchain is available via uv for $(REST_DIR)..."
	@echo "Make sees uv at: $(shell which uv)"
	@echo "Make sees uv version: $(shell uv --version)"
	@UV_PATH=$$(which uv) && echo "Attempting with uv path: $$UV_PATH --version" && $$UV_PATH --version
	@echo "Attempting toolchain install..."
	@echo "Ensuring Python 3.12 is available via uv python install 3.12... (using $(shell which uv) version $(shell uv --version))"
	@uv python install --verbose --preview 3.12
	@PYTHON312_PATH=$$(uv python find 3.12) && echo "Attempting to create venv with Python path: $$PYTHON312_PATH"
	@cd $(REST_DIR) && uv venv -p $$(uv python find 3.12)
	@echo "Syncing dependencies in $(REST_DIR) within activated venv..."
	@cd $(REST_DIR) && \
		echo "Activating venv: $(CURDIR)/$(REST_DIR)/.venv/bin/activate" && \
		. .venv/bin/activate && \
		echo "Running uv sync (uv path: $$(which uv), python path: $$(which python))" && \
		uv sync --quiet && \
		echo "Deactivating venv" && \
		deactivate || (echo "Sync or activation failed"; false)
	@echo "REST virtual environment set up successfully."
	@echo "Ensuring db_api is accessible in REST venv..."
	@cd $(REST_DIR) && source .venv/bin/activate && \
		python -c "import sys; sys.path.insert(0, '$(CURDIR)'); sys.path.insert(0, '$(CURDIR)/packages/db_api'); import db_api" || \
		(echo "db_api not found, attempting to install/reinstall globally then re-check venv..." && cd $(CURDIR) && $(MAKE) install-db-api && cd $(REST_DIR) && source .venv/bin/activate && uv sync --quiet && python -c "import sys; sys.path.insert(0, '$(CURDIR)'); sys.path.insert(0, '$(CURDIR)/packages/db_api'); import db_api")

# Force refresh REST development environment (for dependency issues)
.PHONY: refresh-rest-dev-env
refresh-rest-dev-env: build-db-api
	@echo "Force refreshing REST development environment..."
	@rm -rf $(REST_VENV)
	@$(MAKE) prepare-rest-dev-env

# Create or update .env file if it doesn't exist
.PHONY: ensure-env
ensure-env:
	@if [ ! -f ".env" ]; then \
		echo "Creating .env file in project root..."; \
		if [ -f ".env.example" ]; then \
			echo "Copying from .env.example to .env..."; \
			cp .env.example .env; \
		else \
			echo "Creating a placeholder .env file (as .env.example was not found). Please fill in the values."; \
			echo "# For Development: PostgreSQL Connection Details (edit as needed)" > .env; \
			echo "#POSTGRES_USER=" >> .env; \
			echo "#POSTGRES_PASSWORD=" >> .env; \
			echo "#POSTGRES_DB=arqe_dev" >> .env; \
			echo "#POSTGRES_HOST=localhost" >> .env; \
			echo "#POSTGRES_PORT=5432" >> .env; \
			echo "" >> .env; \
			echo "# DATABASE_URL (optional, overrides above components if set)" >> .env; \
			echo "#DATABASE_URL=postgresql://<user>:<password>@<host>:<port>/<db>" >> .env; \
			echo "" >> .env; \
			echo "# Clerk API key (if using auth)" >> .env; \
			echo "#CLERK_SECRET_KEY=" >> .env; \
			echo "#CLERK_PUBLISHABLE_KEY=" >> .env; \
			echo "" >> .env; \
			echo "# For local development, you might want to mock Clerk authentication" >> .env; \
			echo "#MOCK_CLERK_AUTH=false" >> .env; \
			echo "Placeholder .env file created. Please review and fill in your actual settings."; \
		fi; \
	else \
		echo "Root .env file already exists."; \
	fi

# Create or update .env.test file if it doesn't exist
.PHONY: ensure-env-test
ensure-env-test:
	@echo "Checking/Creating .env.test..."
	@if [ -f ".env.test" ]; then \
		echo "Root .env.test file already exists."; \
	elif [ -f ".env.test.example" ]; then \
		echo "Creating .env.test by copying from .env.test.example..."; \
		cp .env.test.example .env.test; \
		echo ".env.test created from .env.test.example."; \
	else \
		echo "Creating a default .env.test file (.env.test.example not found). Please review."; \
		echo -e "# This is a test environment configuration file. Populate as needed.\n\n" > .env.test; \
		echo -e "# Example: DATABASE_URL=postgresql://testuser:testpassword@localhost:5437/testdb\n" >> .env.test; \
		echo -e "POSTGRES_USER=testuser\n" >> .env.test; \
		echo -e "POSTGRES_PASSWORD=testpassword\n" >> .env.test; \
		echo -e "POSTGRES_DB=testdb\n" >> .env.test; \
		echo -e "POSTGRES_HOST=localhost\n" >> .env.test; \
		echo -e "POSTGRES_PORT=5437\n" >> .env.test; \
		echo -e "TESTING=true\n" >> .env.test; \
		echo -e "MOCK_CLERK_AUTH=true\n" >> .env.test; \
		echo -e "CLERK_SECRET_KEY=\"clerk_secret_key_for_test_123_replace_if_needed\"\n" >> .env.test; \
		echo -e "CLERK_WEBHOOK_SIGNING_SECRET=\"test_secret\"\n" >> .env.test; \
		echo -e "\n# Add other test-specific API keys or flags here if needed, e.g.:\n" >> .env.test; \
		echo -e "# OTHER_API_KEY_FOR_TESTS=test_value\n" >> .env.test; \
		echo "Default .env.test created. Review if necessary."; \
	fi

# New target to prepare essentials for REST integration testing
.PHONY: prepare-test-rest-env
prepare-test-rest-env: generate-schema generate-funcs generate-dbapi build-db-api ensure-db-api ensure-rest-env ensure-env-test
	@echo "REST test environment prerequisites are ready."

# Full development environment setup
.PHONY: setup-dev
setup-dev: prepare-test-rest-env ensure-env setup-hooks
	@echo "-----------------------------------------------------"
	@echo "Development Environment Setup Complete!"
	@echo "-----------------------------------------------------"
	@echo ""
	@echo "IMPORTANT ACTION REQUIRED: CONFIGURE YOUR .env FILES"
	@echo "====================================================="
	@echo "'.env' and '.env.test' files have been created/ensured in your project root:"
	@echo "  - If '.env.example' existed, it was copied to '.env'."
	@echo "  - If '.env.test.example' (or '.env.example') existed, it was copied to '.env.test'."
	@echo "  - Otherwise, placeholder files were created."
	@echo ""
	@echo "==> Please EDIT '.env' with your specific local development settings."
	@echo "    (Database credentials, API keys like Clerk, etc.)"
	@echo "==> Please EDIT '.env.test' with settings for your automated test environment."
	@echo "    (Test database details, mock API keys, etc.)"
	@echo ""
	@echo "Your application WILL NOT RUN CORRECTLY until these files are properly configured."
	@echo ""
	@echo "NEXT STEPS AFTER CONFIGURING .env FILES:"
	@echo "-----------------------------------------"
	@echo "1. Start your database service:"
	@echo "   - To reset and start DEVELOPMENT database (uses .env): make db-reset-dev"
	@echo "   - To reset and start TEST database (uses .env.test): make test-db-reset"
	@echo "   - OR, to just start the database service if already configured: docker compose up -d db"
	@echo ""
	@echo "2. Run the REST API for development (uses .env):"
	@echo "   make run-rest-dev"
	@echo ""
	@echo "3. Run the Portal (if applicable, frontend keys often come from .env):"
	@echo "   make run-portal-dev"
	@echo ""
	@echo "4. To run all main development services together (DB, REST API, Portal - uses .env):"
	@echo "   make dev"
	@echo ""
	@echo "5. To run tests (ensure '.env.test' is configured):"
	@echo "   - Database unit tests: make test-db"
	@echo "   - REST API integration tests (app uses .env.test): make test-rest"
	@echo ""
	@echo "To reset the DEVELOPMENT database (uses .env, wipes 'arqe_db_data'):"
	@echo "  make db-reset-dev"
	@echo ""
	@echo "See Makefile for other useful targets (linting, formatting, etc.)."
	@echo "-----------------------------------------------------"

# --- Setup Test Environment ---
# .PHONY: setup-test-env  # This target will be removed
# setup-test-env: $(DBAPI_TIMESTAMP) ensure-db-api ensure-rest-env ensure-env ensure-env-test
# 	@echo "Test environment ready!"

# --- Linting, Formatting, and Hooks Setup ---
.PHONY: setup-hooks
setup-hooks:
	@echo "Installing pre-commit and setting up hooks..."
	@pip install pre-commit
	@pre-commit install
	@echo "Pre-commit hooks installed. They will run automatically on each commit."

.PHONY: fix-staged
fix-staged: ## Run pre-commit hooks on staged files and re-stage them
	@echo "Running pre-commit hooks on staged files..."
	@# Get list of staged files
	@STAGED_FILES=$$(git diff --cached --name-only --diff-filter=ACM); \
	if [ -n "$$STAGED_FILES" ]; then \
		echo "Running pre-commit on staged files: $$STAGED_FILES"; \
		pre-commit run --files $$STAGED_FILES || true; \
		echo "Re-staging fixed files..."; \
		echo "$$STAGED_FILES" | xargs -r git add; \
		echo "Pre-commit fixes applied and files re-staged. Ready to commit!"; \
	else \
		echo "No staged files to fix."; \
	fi

# =============================================================================
# Python Component Linting and Formatting
# =============================================================================
# Template for new Python components:
# .PHONY: lint-<component>
# lint-<component>:
# 	@echo "Linting <component>..."
# 	@uv run ruff check <component>/ && uv run ruff format --check <component>/
#
# .PHONY: format-<component>
# format-<component>:
# 	@echo "Formatting <component>..."
# 	@uv run ruff check <component>/ --fix && uv run ruff format <component>/

.PHONY: lint-rest
lint-rest: ## Lint REST API code
	@echo "Linting REST API..."
	@uv run ruff check rest/ && uv run ruff format --check rest/

.PHONY: format-rest
format-rest: ## Format REST API code
	@echo "Formatting REST API..."
	@uv run ruff check rest/ --fix && uv run ruff format rest/

.PHONY: lint-tests
lint-tests: ## Lint test files
	@echo "Linting test files..."
	@uv run ruff check tests/ && uv run ruff format --check tests/

.PHONY: format-tests
format-tests: ## Format test files
	@echo "Formatting test files..."
	@uv run ruff check tests/ --fix && uv run ruff format tests/

.PHONY: lint-db
lint-db: ## Lint database schema and function files for sql2pyapi compatibility and security
	@echo "Linting database schema and function files..."
	@python scripts/db_lint.py --no-info

.PHONY: lint-sql
lint-sql: $(FUNCS_OUT) $(SCHEMA_OUT) ## Pre-flight SQL syntax validation using PostgreSQL
	@echo "Validating SQL syntax using PostgreSQL parser..."
	@echo "Checking Docker daemon..."
	@docker info > /dev/null 2>&1 || (echo "Error: Docker daemon is not running or accessible." && exit 1)
	@echo "Starting temporary PostgreSQL container for syntax checking..."
	@TEMP_CONTAINER=$$(docker run -d --rm \
		-v "$$(pwd)/$(SCHEMA_OUT):/tmp/schema.sql:ro" \
		-v "$$(pwd)/$(FUNCS_OUT):/tmp/funcs.sql:ro" \
		-e POSTGRES_PASSWORD=temp postgres:17) && \
	sleep 5 && \
	(echo "Checking schema syntax..." && \
	docker exec $$TEMP_CONTAINER psql -U postgres -d postgres --echo-errors --single-transaction \
		-c "BEGIN; SET client_min_messages = WARNING;" \
		-c "\set ON_ERROR_STOP on" \
		-f /tmp/schema.sql \
		-c "ROLLBACK;" > /dev/null 2>&1 && \
	echo "Schema syntax: ✅" && \
	echo "Checking functions syntax..." && \
	docker exec $$TEMP_CONTAINER psql -U postgres -d postgres --echo-errors --single-transaction \
		-c "BEGIN; SET client_min_messages = WARNING;" \
		-c "\set ON_ERROR_STOP on" \
		-f /tmp/schema.sql \
		-f /tmp/funcs.sql \
		-c "ROLLBACK;" && \
	echo "Functions syntax: ✅" && \
	echo "✅ All SQL syntax is valid" || \
	(echo "❌ SQL syntax errors found in functions. Check the error output above."; exit 1)) && \
	docker stop $$TEMP_CONTAINER > /dev/null 2>&1 || true

.PHONY: lint-rest-db
lint-rest-db: ## Lint REST API for database architecture violations
	@echo "Linting REST API database architecture..."
	@python scripts/rest_db_lint.py rest/app/

.PHONY: lint-all-db-arch
lint-all-db-arch: ## Lint all components for database architecture violations
	@echo "Linting database architecture across all components..."
	@python scripts/rest_db_lint.py rest/app/

.PHONY: lint-service-architecture
lint-service-architecture: ## Lint service architecture for cross-service import violations
	@echo "Linting service architecture boundaries..."
	@python scripts/service_architecture_lint.py

.PHONY: lint-unit-test-db-mocks
lint-unit-test-db-mocks: ## Lint unit tests for database mocking violations
	@echo "Linting unit tests for database mocking violations..."
	@python scripts/unit_test_db_mock_lint.py tests/unit/

.PHONY: lint-architecture
lint-architecture: lint-all-db-arch lint-service-architecture ## Lint all architectural constraints (database and service boundaries)
	@echo "All architecture linting complete."

.PHONY: lint
lint: lint-rest lint-tests lint-db lint-architecture ## Lint all components
	@echo "All linting complete."

.PHONY: format
format: format-rest format-tests ## Format all components
	@echo "All formatting complete."

# --- Development Environment Targets ---

# Run all services in containers
.PHONY: dev-container
dev-container: ## Start all services in containers
	@echo "Starting all services in containers..."
	docker compose up -d
	@echo "All services started in containers. Access the portal at http://localhost:3000 and the API at http://localhost:8000"

# Reset development database (destructive)
.PHONY: db-reset-dev
db-reset-dev: ## Reset development database (destructive)
	@echo "INFO: This target resets the database for the DEVELOPMENT environment using settings from .env."
	@echo "INFO: It will wipe the Docker volume 'arqe_db_data' and re-initialize the 'db' service."
	@echo "WARN: Ensure this is the intended operation, as it is destructive for the dev database data."

	@if [ -z "$(POSTGRES_USER)" ] || [ -z "$(POSTGRES_DB)" ] ; then \
		echo "ERROR: POSTGRES_USER or POSTGRES_DB not found or empty in your .env file (or not sourced by Make)." >&2; \
		echo "INFO: Please ensure .env is configured and sourced by the Makefile." >&2; \
		exit 1; \
	fi

	@echo "Using settings from .env: DB=$(POSTGRES_DB), User=$(POSTGRES_USER)"

	@echo "Stopping and removing DB container (for dev DB: $(POSTGRES_DB))..."
	docker compose stop db
	docker compose rm -f db
	@echo "Removing DB volume 'arqe_db_data'..."
	docker volume rm -f arqe_db_data || true
	@echo "Recreating DB container..."
	docker compose up -d db
	@echo "Waiting for DB to be ready..."
	sleep 5
	@echo "Applying schema and functions..."
	$(MAKE) generate-schema generate-funcs generate-dbapi
	@echo "Applying generated schema to dev DB: $(POSTGRES_DB)..."
	docker compose exec -T \
		-e PGUSER=$(POSTGRES_USER) \
		-e PGDATABASE=$(POSTGRES_DB) \
		-e PGPASSWORD=$(POSTGRES_PASSWORD) \
		db psql < $(SCHEMA_OUT)
	@echo "Applying generated functions to dev DB: $(POSTGRES_DB)..."
	docker compose exec -T \
		-e PGUSER=$(POSTGRES_USER) \
		-e PGDATABASE=$(POSTGRES_DB) \
		-e PGPASSWORD=$(POSTGRES_PASSWORD) \
		db psql < $(FUNCS_OUT)
	@echo "Development database reset complete for DB: $(POSTGRES_DB)"

# Reset staging database (destructive, uses STAGING_DB_URL from .env)
.PHONY: db-reset-staging
db-reset-staging: generate-schema generate-funcs ## Reset staging database (destructive, uses STAGING_DB_URL from .env)
	@echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
	@echo "⚠️  STAGING DATABASE RESET"
	@echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
	@echo ""
	@echo "This will DROP ALL DATA from the staging database and reapply schema."
	@echo ""
	@if [ -z "$(STAGING_DB_URL)" ] ; then \
		echo "ERROR: STAGING_DB_URL not found or empty in your .env file." >&2; \
		echo "INFO: Please set STAGING_DB_URL in your .env file." >&2; \
		echo "Example: STAGING_DB_URL=postgresql://user:password@localhost:5433/dbname" >&2; \
		exit 1; \
	fi
	@if ! (echo "$(STAGING_DB_URL)" | grep -q "staging" || echo "$(STAGING_DB_URL)" | grep -q "localhost:543[23]"); then \
		echo "ERROR: STAGING_DB_URL must contain 'staging' in hostname or use localhost:5432/5433 (Cloud SQL Proxy) for safety." >&2; \
		echo "Current URL: $(STAGING_DB_URL)" >&2; \
		exit 1; \
	fi
	@echo "Using STAGING_DB_URL: $(STAGING_DB_URL)"
	@if [ "$(SKIP_CONFIRM)" != "1" ]; then \
		read -p "⚠️  Continue? [y/N] " confirm && [ "$$confirm" = "y" ] || exit 1; \
	fi
	@echo "Dropping all owned objects in staging database..."
	@psql "$(STAGING_DB_URL)" -c "DROP OWNED BY arqeuser CASCADE;" || echo "Warning: DROP OWNED failed (database might be empty)"
	@echo "Applying schema to staging database..."
	@psql "$(STAGING_DB_URL)" < $(SCHEMA_OUT)
	@echo "Applying functions to staging database..."
	@psql "$(STAGING_DB_URL)" < $(FUNCS_OUT)
	@echo "Staging database reset complete!"

# Connect to development database via psql
.PHONY: psql-dev
psql-dev: ## Connect to development database via psql
	@echo "Connecting to DEVELOPMENT database '$(POSTGRES_DB)' as user '$(POSTGRES_USER)'..."
	@echo "Ensure the 'db' service is running (e.g., via 'docker compose up -d db' or 'make dev')."
	@if [ -z "$(POSTGRES_USER)" ] || [ -z "$(POSTGRES_DB)" ] ; then \
		echo "ERROR: POSTGRES_USER or POSTGRES_DB not found or empty in your .env file (or not sourced by Make)." >&2; \
		echo "INFO: Please ensure .env is configured and sourced by the Makefile." >&2; \
		exit 1; \
	fi
	docker compose exec -it -e PGUSER=$(POSTGRES_USER) \
		-e PGDATABASE=$(POSTGRES_DB) \
		-e PGPASSWORD=$(POSTGRES_PASSWORD) \
		db psql

# Execute a SQL query on the development database
.PHONY: psql-dev-query
psql-dev-query: ## Execute a SQL query on the development database. Usage: make psql-dev-query QUERY="SELECT * FROM your_table;"
	@echo "Executing query on DEVELOPMENT database '$(POSTGRES_DB)' as user '$(POSTGRES_USER)'..."
	@echo "Ensure the 'db' service is running (e.g., via 'docker compose up -d db' or 'make dev')."
	@if [ -z "$(POSTGRES_USER)" ] || [ -z "$(POSTGRES_DB)" ] ; then \
		echo "ERROR: POSTGRES_USER or POSTGRES_DB not found or empty in your .env file (or not sourced by Make)." >&2; \
		echo "INFO: Please ensure .env is configured and sourced by the Makefile." >&2; \
		exit 1; \
	fi
	@if [ -z "$(QUERY)" ]; then \
		echo "ERROR: QUERY variable is not set. Usage: make psql-dev-query QUERY=\"SELECT * FROM your_table;\"" >&2; \
		exit 1; \
	fi
	docker compose exec -T \
		-e PGUSER=$(POSTGRES_USER) \
		-e PGDATABASE=$(POSTGRES_DB) \
		-e PGPASSWORD=$(POSTGRES_PASSWORD) \
		db psql -c "$$QUERY"

# Connect to staging database via psql
.PHONY: psql-staging
psql-staging: ## Connect to staging database (uses STAGING_DB_URL from .env)
	@if [ -z "$(STAGING_DB_URL)" ] ; then \
		echo "ERROR: STAGING_DB_URL not found or empty in your .env file." >&2; \
		echo "INFO: Please set STAGING_DB_URL in your .env file." >&2; \
		echo "Example: STAGING_DB_URL=postgresql://user:password@localhost:5433/dbname" >&2; \
		exit 1; \
	fi
	@echo "Connecting to STAGING database..."
	@psql "$(STAGING_DB_URL)"

# Execute a SQL query on the staging database
.PHONY: psql-staging-query
psql-staging-query: ## Execute a SQL query on the staging database. Usage: make psql-staging-query QUERY="SELECT * FROM your_table;"
	@if [ -z "$(STAGING_DB_URL)" ] ; then \
		echo "ERROR: STAGING_DB_URL not found or empty in your .env file." >&2; \
		exit 1; \
	fi
	@if [ -z "$(QUERY)" ]; then \
		echo "ERROR: QUERY variable is not set. Usage: make psql-staging-query QUERY=\"SELECT * FROM your_table;\"" >&2; \
		exit 1; \
	fi
	@echo "Executing query on STAGING database..."
	@psql "$(STAGING_DB_URL)" -c "$(QUERY)"

# --- Cloud SQL Proxy Management ---

.PHONY: sql-proxy-staging-start
sql-proxy-staging-start: ## Start Cloud SQL Proxy for staging database
	@scripts/cloud-sql-proxy-wrapper.sh

.PHONY: sql-proxy-staging-stop
sql-proxy-staging-stop: ## Stop staging Cloud SQL Proxy
	@if [ -f /tmp/cloud-sql-proxy.pid ]; then \
		kill $$(cat /tmp/cloud-sql-proxy.pid) && rm /tmp/cloud-sql-proxy.pid; \
		echo "Staging Cloud SQL Proxy stopped"; \
	else \
		echo "No staging proxy PID file found"; \
	fi

.PHONY: sql-proxy-staging-status
sql-proxy-staging-status: ## Check staging Cloud SQL Proxy status
	@if [ -f /tmp/cloud-sql-proxy.pid ]; then \
		PID=$$(cat /tmp/cloud-sql-proxy.pid); \
		if ps -p $$PID > /dev/null; then \
			echo "Staging Cloud SQL Proxy is running (PID: $$PID)"; \
		else \
			echo "Staging Cloud SQL Proxy PID file exists but process is not running"; \
			rm /tmp/cloud-sql-proxy.pid; \
		fi; \
	else \
		echo "Staging Cloud SQL Proxy is not running"; \
	fi

# Helper function to ensure proxy is running when needed
.PHONY: ensure-proxy
ensure-proxy:
	@bash -c 'source scripts/ensure-proxy.sh && ensure_proxy_running'

# --- Docker Image Building and Linting ---

# Target to build the REST API Docker image with timestamp tracking
$(REST_IMAGE_TIMESTAMP): $(REST_SOURCES) $(DBAPI_TIMESTAMP)
	@echo "Building production Docker image for REST API (arqe-rest-prod:latest)..."
	@docker build --no-cache -f rest/Dockerfile -t arqe-rest-prod:latest .
	@touch $(REST_IMAGE_TIMESTAMP)
	@echo "Production REST API image built successfully: arqe-rest-prod:latest"

.PHONY: build-rest-image
build-rest-image: $(REST_IMAGE_TIMESTAMP) ## Build production Docker image for REST API

.PHONY: lint-dockerfile
lint-dockerfile: ## Lint Dockerfiles with Hadolint
	@echo "Running Hadolint on Dockerfiles..."
	@if ! command -v docker &> /dev/null; then \
		echo "Error: Docker is not installed or not in PATH. Please install Docker to use this target."; \
		exit 1; \
	fi
	@echo "Linting rest/Dockerfile..."
	@docker run --rm -i hadolint/hadolint < rest/Dockerfile
	@if [ -f "rest/Dockerfile.dev" ]; then \
		echo "Linting rest/Dockerfile.dev..."; \
		docker run --rm -i hadolint/hadolint < rest/Dockerfile.dev; \
	fi
	@echo "Dockerfile linting complete."

# --- Seed Data Targets ---

.PHONY: seed-dev-minimal seed-dev-quick seed-dev-full seed-dev-data seed-staging-minimal seed-staging-full seed-staging-data clear-seed-data clear-staging-data

seed-dev-minimal: ensure-db-api ## Seed database with minimal dev data (test users, 2 years, fast)
	cd scripts && python -m seed_data dev-minimal --database-target development --optimize-db $(SEED_ARGS)

seed-dev-quick: ensure-db-api ## Seed database with quick dev data (multiple users, 2 months, very fast)
	cd scripts && python -m seed_data dev-quick --database-target development --optimize-db $(SEED_ARGS)

seed-dev-full: ensure-db-api ## Seed local development database with full data (multiple users, 3 years)
	cd scripts && python -m seed_data dev-full --database-target development --optimize-db $(SEED_ARGS)

seed-dev-data: seed-dev-full ## Alias for seed-dev-full (for backward compatibility)

seed-staging-full: ensure-db-api ## Seed staging database with team members (requires STAGING_DB_URL, use SEED_ARGS for options)
	@echo "🚨 WARNING: This will seed the staging database"
	@echo "Ensure STAGING_DB_URL is set and TEAM_MEMBER_*_CLERK_ID variables are configured"
	@if [ "$(SKIP_CONFIRM)" != "1" ]; then \
		read -p "Continue? [y/N] " confirm && [ "$$confirm" = "y" ] || exit 1; \
	fi
	cd scripts && python -m seed_data staging-full --database-target staging $(SEED_ARGS)

seed-staging-data: seed-staging-full ## Alias for seed-staging-full (for backward compatibility)

seed-staging-minimal: ensure-db-api ## Seed staging database with minimal data (test users, 2 years, fast)
	@echo "🚀 Fast seeding staging database with minimal data (test users, 2 years)..."
	@if [ -z "$(STAGING_DB_URL)" ] ; then \
		echo "ERROR: STAGING_DB_URL not found or empty in your .env file." >&2; \
		echo "INFO: Please set STAGING_DB_URL in your .env file." >&2; \
		exit 1; \
	fi
	@echo "Using STAGING_DB_URL: $(STAGING_DB_URL)"
	@if [ "$(SKIP_CONFIRM)" != "1" ]; then \
		read -p "⚠️  Seed staging database with minimal data? [y/N] " confirm && [ "$$confirm" = "y" ] || exit 1; \
	fi
	cd scripts && python -m seed_data staging-minimal --database-target staging --optimize-db $(SEED_ARGS)

clear-dev-data: ensure-db-api ## Clear all seed data from local development database
	cd scripts && python -m seed_data development --clear-only --database-target development

clear-staging-data: ensure-db-api ## Clear all seed data from staging database
	@echo "🚨 WARNING: This will clear ALL data from the staging database"
	@read -p "Continue? [y/N] " confirm && [ "$$confirm" = "y" ] || exit 1
	cd scripts && python -m seed_data staging --clear-only --database-target staging

# Convenience targets for setting up development environment with seed data
.PHONY: setup-dev-minimal setup-dev-full
setup-dev-minimal: setup-dev ## Fast development environment setup with minimal seed data (test users, 2 years)
	@echo "🚀 Fast development setup will:"
	@echo "  1. DROP ALL DATA in the development database (db-reset-dev)"
	@echo "  2. Seed the development database with minimal data (seed-dev-minimal)"
	@echo ""
	@read -p "⚠️  Proceed with development setup? [y/N] " confirm && [ "$$confirm" = "y" ] || exit 1
	@echo "Step 1/2: Resetting development database..."
	@$(MAKE) db-reset-dev SKIP_CONFIRM=1
	@echo "Step 2/2: Seeding development database..."
	@$(MAKE) seed-dev-minimal SKIP_CONFIRM=1
	@echo "✅ Development environment ready with minimal seed data"

setup-dev-full: setup-dev ## Complete development environment setup with full seed data (multiple users, 3 years)
	@echo "🚨 WARNING: Complete development setup will:"
	@echo "  1. DROP ALL DATA in the development database (db-reset-dev)"
	@echo "  2. Seed the development database with full data (seed-dev-full)"
	@echo ""
	@read -p "⚠️  Proceed with complete development setup? [y/N] " confirm && [ "$$confirm" = "y" ] || exit 1
	@echo "Step 1/2: Resetting development database..."
	@$(MAKE) db-reset-dev SKIP_CONFIRM=1
	@echo "Step 2/2: Seeding development database..."
	@$(MAKE) seed-dev-full SKIP_CONFIRM=1
	@echo "✅ Development environment ready with full seed data"

# =============================================================================
# DATABASE MIGRATION TARGETS
# =============================================================================

# Migration system variables
MIGRATION_SCRIPTS_DIR = scripts/migration
MIGRATION_GENERATOR = $(MIGRATION_SCRIPTS_DIR)/generator.py
MIGRATION_RUNNER = $(MIGRATION_SCRIPTS_DIR)/runner.py
MIGRATION_VALIDATOR = $(MIGRATION_SCRIPTS_DIR)/validator.py

# Database URL for migrations (default to local development)
MIGRATION_DB_URL ?= postgresql://$(POSTGRES_USER):$(POSTGRES_PASSWORD)@$(POSTGRES_HOST):$(POSTGRES_PORT)/$(POSTGRES_DB)


.PHONY: migration-init migration-generate migration-status-dev migration-status-staging migration-status-production migration-check migrate lint-migration deploy-with-migration

migration-init: ## Initialize migration system for the first time
	@echo "🚀 Initializing migration system..."
	python scripts/migration/init.py --db-dir db

migration-generate: ## Generate migration from schema changes. Usage: make migration-generate MSG="description"
	@if [ -z "$(MSG)" ]; then \
		echo "❌ Error: MSG parameter is required"; \
		echo "Usage: make migration-generate MSG=\"add user email column\""; \
		exit 1; \
	fi
	@echo "🔄 Generating migration: $(MSG)"
	python $(MIGRATION_GENERATOR) --db-url "$(MIGRATION_DB_URL)" --db-dir db --message "$(MSG)"

migration-check: ## Validate that migrations match current schema
	@echo "🔍 Validating migration consistency..."
	python $(MIGRATION_VALIDATOR) --db-url "$(MIGRATION_DB_URL)" --db-dir db

# Migration status operations (check actual database state)
migration-status-dev: ## Show migration status for development database
	@echo "📊 Checking migration status (development)..."
	python $(MIGRATION_RUNNER) --db-url "$(MIGRATION_DB_URL)" --db-dir db --status

migration-status-staging: ## Show migration status for staging database
	@if [ -z "$(STAGING_DB_URL)" ]; then \
		echo "❌ Error: STAGING_DB_URL not set"; \
		exit 1; \
	fi
	@echo "📊 Checking migration status (staging)..."
	python $(MIGRATION_RUNNER) --db-url "$(STAGING_DB_URL)" --db-dir db --status

migration-status-production: ## Show migration status for production database (requires proxy)
	@echo "📊 Checking migration status (production)..."
	@echo "🔐 Fetching production credentials..."
	@PROD_DB_URL=$$(gcloud secrets versions access latest --secret=db-production-cloudsql 2>/dev/null); \
	if [ -z "$$PROD_DB_URL" ]; then \
		echo "❌ Error: Could not fetch db-production-cloudsql secret"; \
		echo "   Make sure you're authenticated: gcloud auth application-default login"; \
		exit 1; \
	fi; \
	PROD_DB_URL_LOCAL=$$(echo "$$PROD_DB_URL" | sed 's|host=/cloudsql/[^?]*|host=localhost\&port=5434|'); \
	if ! lsof -Pi :5434 -sTCP:LISTEN -t >/dev/null 2>&1; then \
		echo "❌ Error: Cloud SQL Proxy not running on port 5434"; \
		echo "   Run: make sql-proxy-production-start"; \
		exit 1; \
	fi; \
	python $(MIGRATION_RUNNER) --db-url "$$PROD_DB_URL_LOCAL" --db-dir db --status

lint-migration: ## Lint migration files for dangerous patterns and best practices
	@echo "🔍 Linting migration files..."
	python $(MIGRATION_LINTER) --db-dir db

# Environment-specific migration targets
migrate-dev: generate-schema generate-funcs ## Apply migrations to development database
	@echo "🚀 Migrating development database..."
	python $(MIGRATION_RUNNER) --db-url "$(MIGRATION_DB_URL)" --db-dir db

migrate-staging: generate-schema generate-funcs ## Apply migrations to staging database
	@if [ -z "$(STAGING_DB_URL)" ]; then \
		echo "❌ Error: STAGING_DB_URL not set"; \
		exit 1; \
	fi
	@echo "🚀 Migrating staging database..."
	python $(MIGRATION_RUNNER) --db-url "$(STAGING_DB_URL)" --db-dir db

migrate-production: generate-schema generate-funcs ## Apply migrations to production database (DANGEROUS)
	@echo "⚠️  PRODUCTION DATABASE MIGRATION"
	@echo "This will apply pending migrations to the production database."
	@echo ""
	@echo "Prerequisites:"
	@echo "  1. Cloud SQL Proxy must be running (make sql-proxy-production-start)"
	@echo "  2. Migrations tested on staging first"
	@echo "  3. You understand what changes will be applied"
	@echo ""
	@if [ "$(PRODUCTION_MIGRATE_CONFIRM)" != "yes" ]; then \
		echo "❌ Safety check failed: PRODUCTION_MIGRATE_CONFIRM must be set to 'yes'"; \
		echo ""; \
		echo "If you're sure you want to migrate production, run:"; \
		echo "  make migrate-production PRODUCTION_MIGRATE_CONFIRM=yes"; \
		echo ""; \
		exit 1; \
	fi
	@echo "🔐 Fetching production credentials..."
	@PROD_DB_URL=$$(gcloud secrets versions access latest --secret=db-production-cloudsql 2>/dev/null); \
	if [ -z "$$PROD_DB_URL" ]; then \
		echo "❌ Error: Could not fetch db-production-cloudsql secret"; \
		exit 1; \
	fi; \
	PROD_DB_URL_LOCAL=$$(echo "$$PROD_DB_URL" | sed 's|host=/cloudsql/[^?]*|host=localhost\&port=5434|'); \
	if ! lsof -Pi :5434 -sTCP:LISTEN -t >/dev/null 2>&1; then \
		echo "❌ Error: Cloud SQL Proxy not running on port 5434"; \
		echo "   Run: make sql-proxy-production-start"; \
		exit 1; \
	fi; \
	echo "🚀 Applying migrations to production..."; \
	python $(MIGRATION_RUNNER) --db-url "$$PROD_DB_URL_LOCAL" --db-dir db

# --- Cleaning Targets ---

# Light clean: generated files and build artifacts (keeps environments)
.PHONY: clean
clean: ## Clean generated files and build artifacts (keeps virtual environments)
	@echo "Cleaning up generated files and artifacts..."
	@rm -f $(SCHEMA_OUT) $(FUNCS_OUT) $(DBAPI_OUT) $(DBAPI_TIMESTAMP)
	@echo "Cleaning timestamp files..."
	@rm -f $(REST_IMAGE_TIMESTAMP) $(PORTAL_SETUP_TIMESTAMP)
	@echo "Cleaning db_api package build artifacts..."
	@rm -rf $(DBAPI_PKG_DIR)/build $(DBAPI_DIST_DIR) $(DBAPI_PKG_DIR)/*.egg-info
	@echo "Cleaning Python cache files..."
	@find . -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true
	@find . -type f -name '*.pyc' -delete 2>/dev/null || true
	@find . -type d -name '.pytest_cache' -exec rm -rf {} + 2>/dev/null || true

.PHONY: clean-test-envs
clean-test-envs: ## Clean all test virtual environments
	@echo "Cleaning test virtual environments..."
	@rm -rf tests/system/rest/.venv
	@rm -rf tests/unit/db/.venv
	@rm -rf $(REST_VENV)
	@echo "Test environments cleaned."

.PHONY: clean-cache
clean-cache: ## Clean UV cache (useful for dependency issues)
	@echo "Cleaning UV cache..."
	@uv cache clean
	@echo "UV cache cleaned."
	@echo "Cleaning Ruff cache..."
	@rm -rf .ruff_cache
	@echo "Cleaning system test artifacts..."
	@rm -rf tests/system/rest/arqe_system_tests_rest.egg-info
	@echo "Light clean complete."

# Clean all virtual environments and node_modules
.PHONY: clean-envs
clean-envs: ## Clean all virtual environments and node_modules
	@echo "Cleaning virtual environments..."
	@rm -rf $(REST_VENV)
	@rm -rf $(TEST_DB_VENV)
	@rm -rf .venv
	@echo "Cleaning system test virtual environments..."
	@rm -rf tests/system/rest/.venv
	@echo "Cleaning Node.js dependencies..."
	@rm -rf $(PORTAL_NODE_MODULES)
	@echo "Environment clean complete."

# Deep clean: everything (generated files + environments + caches)
.PHONY: clean-all
clean-all: clean clean-envs ## Deep clean: remove all generated files, environments, and caches
	@echo "Performing deep clean..."
	@echo "Cleaning Docker build cache (if Docker is available)..."
	@if command -v docker >/dev/null 2>&1; then \
		docker system prune -f --filter "label=project=arqe" 2>/dev/null || true; \
	fi
	@echo "Deep clean complete. Run 'make dev-setup' to reinitialize the development environment."

# =============================================================================
# HELP TARGET
# =============================================================================

.PHONY: help
help: ## Show this help message
	@echo "Arqe Project - Available Make Targets"
	@echo "====================================="
	@echo ""
	@echo "Core Build Targets:"
	@grep -E '^[a-zA-Z_-]+:.*## .*$$' Makefile | grep -E "^(generate-schema|generate-funcs|generate-dbapi|build-)" | sort | awk -F': *.*## *' '{printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Database Operations:"
	@grep -E '^[a-zA-Z_-]+:.*## .*$$' Makefile | grep -E "^(psql-|db-|migrate|seed-|clear-.*-data)" | sort | awk -F': *.*## *' '{printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Testing Targets:"
	@grep -E '^[a-zA-Z_-]+:.*## .*$$' Makefile | grep -E "^test" | sort | awk -F': *.*## *' '{printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Development Environment:"
	@grep -E '^[a-zA-Z_-]+:.*## .*$$' Makefile | grep -E "^(setup|run-.*-dev|dev-|ensure-|install-|fix-staged)" | sort | awk -F': *.*## *' '{printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Code Quality:"
	@grep -E '^[a-zA-Z_-]+:.*## .*$$' Makefile | grep -E "^(lint|format)" | grep -v -E "^(test-unit-)" | sort | awk -F': *.*## *' '{printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Data Management:"
	@echo ""
	@echo "Infrastructure:"
	@grep -E '^[a-zA-Z_-]+:.*## .*$$' Makefile | grep -E "^(infra-|sql-proxy-)" | sort | awk -F': *.*## *' '{printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Deployment & Operations:"
	@grep -E '^[a-zA-Z_-]+:.*## .*$$' Makefile | grep -E "^(deploy-|production-|logs)" | sort | awk -F': *.*## *' '{printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Cleanup:"
	@grep -E '^[a-zA-Z_-]+:.*## .*$$' Makefile | grep -E "^clean" | sort | awk -F': *.*## *' '{printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Use 'make <target>' to run a specific target."

setup-staging: setup-staging-full ## Complete staging setup (alias for setup-staging-full)

setup-staging-minimal: ## Fast staging setup (auto-starts Cloud SQL Proxy, no passwords needed)
	@echo "🚀 Fast staging setup will:"
	@echo "  1. DROP ALL DATA in the staging database (staging-db-reset)"
	@echo "  2. Seed the staging database with minimal data (seed-staging-minimal)"
	@echo ""
	@if [ -z "$(STAGING_DB_URL)" ] ; then \
		echo "ERROR: STAGING_DB_URL not found or empty in your .env file." >&2; \
		echo "INFO: Please set STAGING_DB_URL in your .env file." >&2; \
		echo "Example: STAGING_DB_URL=postgresql://user:password@staging-host:5432/dbname" >&2; \
		exit 1; \
	fi
	@echo "Using STAGING_DB_URL: $(STAGING_DB_URL)"
	@read -p "⚠️  Proceed with fast staging setup? [y/N] " confirm && [ "$$confirm" = "y" ] || exit 1

	@echo "Step 1/2: Resetting staging database..."
	@$(MAKE) db-reset-staging SKIP_CONFIRM=1
	@echo "Step 2/2: Seeding staging database with minimal data..."
	@$(MAKE) seed-staging-minimal SKIP_CONFIRM=1
	@echo "🎉 Fast staging setup finished successfully!"

setup-staging-full: ## Complete staging setup: reset database, and full seed data
	@echo "🚨 WARNING: Complete staging setup will:"
	@echo "  1. DROP ALL DATA in the staging database (staging-db-reset)"
	@echo "  2. Seed the staging database with team data (seed-staging-data)"
	@echo ""
	@if [ -z "$(STAGING_DB_URL)" ] ; then \
		echo "ERROR: STAGING_DB_URL not found or empty in your .env file." >&2; \
		echo "INFO: Please set STAGING_DB_URL in your .env file." >&2; \
		echo "Example: STAGING_DB_URL=postgresql://user:password@staging-host:5432/dbname" >&2; \
		exit 1; \
	fi
	@echo "Using STAGING_DB_URL: $(STAGING_DB_URL)"
	@read -p "⚠️  Proceed with complete staging setup? [y/N] " confirm && [ "$$confirm" = "y" ] || exit 1

	@echo "Step 1/2: Resetting staging database..."
	@$(MAKE) db-reset-staging SKIP_CONFIRM=1
	@echo "Step 2/2: Seeding staging database..."
	@$(MAKE) seed-staging-full SKIP_CONFIRM=1
	@echo "🎉 Complete staging setup finished successfully!"

# =============================================================================
# TERRAFORM INFRASTRUCTURE TARGETS
# =============================================================================

test-unit-terraform: ## Run Terraform unit tests (validation and format check)
	@echo "Running Terraform validation..."
	terraform fmt -check -recursive infra/terraform/
	cd infra/terraform/environments/test && terraform init
	cd infra/terraform/environments/test && terraform validate

format-terraform: ## Format Terraform files
	@echo "Formatting Terraform files..."
	terraform fmt -recursive infra/terraform/

test-terraform-integration: ## Run Terraform integration tests (manual)
	@echo "Running integration tests (manual)..."
	@echo "Follow checklist in plans/infrastructure-as-code.md#integration-test-checklist"

# Check GCP authentication and refresh if needed
ensure-gcp-auth:
	@echo "🔐 Checking GCP authentication..."
	@if ! gcloud auth application-default print-access-token >/dev/null 2>&1; then \
		echo "⚠️  GCP authentication expired. Re-authenticating..."; \
		gcloud auth application-default login; \
	else \
		echo "✅ GCP authentication is valid"; \
	fi

infra-status-staging: ensure-gcp-auth ## Show staging infrastructure status and drift
	@echo "🔍 Checking staging infrastructure status..."
	cd infra/terraform/environments/staging && terraform plan

infra-status-production: ensure-gcp-auth ## Show production infrastructure status and drift
	@echo "🔍 Checking production infrastructure status..."
	cd infra/terraform/environments/production && terraform plan

# =============================================================================
# PRODUCTION DATABASE OPERATIONS
# =============================================================================

.PHONY: sql-proxy-production-start
sql-proxy-production-start: ## Start Cloud SQL Proxy for production database (port 5434)
	@scripts/cloud-sql-proxy-production.sh

.PHONY: sql-proxy-production-stop
sql-proxy-production-stop: ## Stop production Cloud SQL Proxy
	@if [ -f /tmp/cloud-sql-proxy-production.pid ]; then \
		PID=$$(cat /tmp/cloud-sql-proxy-production.pid); \
		if ps -p $$PID > /dev/null 2>&1; then \
			kill $$PID && rm /tmp/cloud-sql-proxy-production.pid; \
			echo "✅ Production SQL proxy stopped"; \
		else \
			echo "⚠️  PID file exists but process not running"; \
			rm /tmp/cloud-sql-proxy-production.pid; \
		fi; \
	else \
		echo "ℹ️  Production SQL proxy not running"; \
	fi

.PHONY: sql-proxy-production-status
sql-proxy-production-status: ## Check production SQL proxy status
	@if [ -f /tmp/cloud-sql-proxy-production.pid ]; then \
		PID=$$(cat /tmp/cloud-sql-proxy-production.pid); \
		if ps -p $$PID > /dev/null 2>&1; then \
			echo "✅ Production SQL proxy is running (PID: $$PID, localhost:5434)"; \
		else \
			echo "❌ PID file exists but process not running"; \
		fi; \
	else \
		echo "❌ Production SQL proxy not running"; \
		echo "Run 'make sql-proxy-production-start' to start"; \
	fi

.PHONY: psql-production
psql-production: ## Connect to production database (fetches credentials from Secret Manager)
	@echo "🔐 Fetching production credentials from Secret Manager..."
	@PROD_DB_URL=$$(gcloud secrets versions access latest --secret=db-production-cloudsql 2>/dev/null); \
	if [ -z "$$PROD_DB_URL" ]; then \
		echo "❌ Error: Could not fetch db-production-cloudsql secret"; \
		echo "   Make sure you're authenticated: gcloud auth application-default login"; \
		exit 1; \
	fi; \
	PROD_DB_URL_LOCAL=$$(echo "$$PROD_DB_URL" | sed 's|host=/cloudsql/[^?]*|host=localhost\&port=5434|'); \
	echo ""; \
	echo "⚠️  PRODUCTION DATABASE"; \
	echo "Connected to: production-cloudsql via localhost:5434"; \
	echo ""; \
	if ! lsof -Pi :5434 -sTCP:LISTEN -t >/dev/null 2>&1; then \
		echo "❌ Error: Cloud SQL Proxy not running on port 5434"; \
		echo "   Run: make sql-proxy-production-start"; \
		exit 1; \
	fi; \
	psql "$$PROD_DB_URL_LOCAL"

.PHONY: psql-production-query
psql-production-query: ## Execute a query on production database (usage: make psql-production-query QUERY="SELECT ...")
	@if [ -z "$(QUERY)" ]; then \
		echo "❌ Error: QUERY parameter required"; \
		echo "   Usage: make psql-production-query QUERY=\"SELECT version();\""; \
		exit 1; \
	fi
	@echo "🔐 Fetching production credentials..."
	@PROD_DB_URL=$$(gcloud secrets versions access latest --secret=db-production-cloudsql 2>/dev/null); \
	if [ -z "$$PROD_DB_URL" ]; then \
		echo "❌ Error: Could not fetch production credentials"; \
		exit 1; \
	fi; \
	PROD_DB_URL_LOCAL=$$(echo "$$PROD_DB_URL" | sed 's|host=/cloudsql/[^?]*|host=localhost\&port=5434|'); \
	if ! lsof -Pi :5434 -sTCP:LISTEN -t >/dev/null 2>&1; then \
		echo "❌ Error: Cloud SQL Proxy not running on port 5434"; \
		echo "   Run: make sql-proxy-production-start"; \
		exit 1; \
	fi; \
	echo "⚠️  Executing query on PRODUCTION database..."; \
	echo ""; \
	psql "$$PROD_DB_URL_LOCAL" -c "$(QUERY)"

.PHONY: db-init-production
db-init-production: generate-schema generate-funcs ## ONE-TIME: Initialize production database (requires PRODUCTION_INIT_CONFIRM=yes)
	@echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
	@echo "⚠️  PRODUCTION DATABASE INITIALIZATION"
	@echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
	@echo ""
	@echo "This will initialize the PRODUCTION database with:"
	@echo "  • Database schema (tables, indexes, constraints)"
	@echo "  • SQL functions (API layer)"
	@echo ""
	@echo "⚠️  This should ONLY be run:"
	@echo "  • During initial production setup"
	@echo "  • On an EMPTY database"
	@echo "  • After disaster recovery"
	@echo ""
	@echo "❌ DO NOT run this on an existing production database!"
	@echo "❌ This is NOT for migrations (use db-migrate-production)"
	@echo ""
	@if [ "$(PRODUCTION_INIT_CONFIRM)" != "yes" ]; then \
		echo "❌ Safety check failed: PRODUCTION_INIT_CONFIRM must be set to 'yes'"; \
		echo ""; \
		echo "If you're sure you want to initialize production, run:"; \
		echo "  make db-init-production PRODUCTION_INIT_CONFIRM=yes"; \
		echo ""; \
		exit 1; \
	fi
	@echo "✓ Confirmation received"
	@echo ""
	@echo "🔐 Fetching production credentials..."
	@PROD_DB_URL=$$(gcloud secrets versions access latest --secret=db-production-cloudsql 2>/dev/null); \
	if [ -z "$$PROD_DB_URL" ]; then \
		echo "❌ Error: Could not fetch production credentials"; \
		exit 1; \
	fi; \
	PROD_DB_URL_LOCAL=$$(echo "$$PROD_DB_URL" | sed 's|host=/cloudsql/[^?]*|host=localhost\&port=5434|'); \
	if ! lsof -Pi :5434 -sTCP:LISTEN -t >/dev/null 2>&1; then \
		echo "❌ Error: Cloud SQL Proxy not running on port 5434"; \
		echo "   Run: make sql-proxy-production-start"; \
		exit 1; \
	fi; \
	echo "✓ Proxy connection verified"; \
	echo ""; \
	echo "Checking if database is empty..."; \
	TABLE_COUNT=$$(psql "$$PROD_DB_URL_LOCAL" -t -c "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public';" | tr -d ' '); \
	if [ "$$TABLE_COUNT" -gt 0 ]; then \
		echo "❌ ERROR: Database is NOT empty (found $$TABLE_COUNT tables)"; \
		echo ""; \
		echo "This target is only for initializing empty databases."; \
		echo "For schema updates, use: make db-migrate-production"; \
		echo ""; \
		exit 1; \
	fi; \
	echo "✓ Database is empty"; \
	echo ""; \
	echo "Applying schema to production..."; \
	psql "$$PROD_DB_URL_LOCAL" < $(SCHEMA_OUT); \
	echo "✓ Schema applied"; \
	echo ""; \
	echo "Applying functions to production..."; \
	psql "$$PROD_DB_URL_LOCAL" < $(FUNCS_OUT); \
	echo "✓ Functions applied"; \
	echo ""; \
	echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"; \
	echo "✅ Production database initialized successfully"; \
	echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"; \
	echo ""; \
	echo "Next steps:"; \
	echo "  1. Seed data: make seed-production-minimal PRODUCTION_SEED_CONFIRM=yes"; \
	echo "  3. Verify: make psql-production-query QUERY=\"SELECT COUNT(*) FROM users;\""; \
	echo ""

.PHONY: seed-production-minimal
seed-production-minimal: ensure-db-api ## Seed production database with minimal data (requires PRODUCTION_SEED_CONFIRM=yes)
	@echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
	@echo "⚠️  PRODUCTION DATABASE SEEDING"
	@echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
	@echo ""
	@echo "This will seed the production database with minimal test data:"
	@echo "  • Test users with sample data"
	@echo "  • Minimal dataset for testing"
	@echo ""
	@if [ "$(PRODUCTION_SEED_CONFIRM)" != "yes" ]; then \
		echo "❌ Safety check: PRODUCTION_SEED_CONFIRM must be 'yes'"; \
		echo ""; \
		echo "Run: make seed-production-minimal PRODUCTION_SEED_CONFIRM=yes"; \
		exit 1; \
	fi
	@echo "🔐 Fetching production credentials..."
	@PROD_DB_URL=$$(gcloud secrets versions access latest --secret=db-production-cloudsql 2>/dev/null); \
	if [ -z "$$PROD_DB_URL" ]; then \
		echo "❌ Error: Could not fetch production credentials"; \
		exit 1; \
	fi; \
	PROD_DB_URL_LOCAL=$$(echo "$$PROD_DB_URL" | sed 's|host=/cloudsql/[^?]*|host=localhost\&port=5434|'); \
	if ! lsof -Pi :5434 -sTCP:LISTEN -t >/dev/null 2>&1; then \
		echo "❌ Error: Cloud SQL Proxy not running"; \
		echo "   Run: make sql-proxy-production-start"; \
		exit 1; \
	fi; \
	echo ""; \
	echo "Generating seed data for production..."; \
	PYTHONPATH="packages/db_api:$$PYTHONPATH" DATABASE_URL="$$PROD_DB_URL_LOCAL" \
	uv run python scripts/seed_data/seed.py \
		--mode minimal \
		--period-start 2023-01-01 \
		--period-end 2024-12-31; \
	echo ""; \
	echo "✅ Production database seeded successfully"

# =============================================================================
# VERSION MANAGEMENT & PRODUCTION DEPLOYMENT
# =============================================================================

.PHONY: production-version
production-version: ## Show current production version
	@git describe --tags --abbrev=0 2>/dev/null || echo "No versions yet (use: make deploy-production VERSION=0.1.0)"

.PHONY: production-changelog
production-changelog: ## Show commits since last production release
	@latest_tag=$$(git describe --tags --abbrev=0 2>/dev/null); \
	if [ -z "$$latest_tag" ]; then \
		echo "No previous version. All commits:"; \
		git log --oneline; \
	else \
		echo "Changes since $$latest_tag:"; \
		git log $$latest_tag..HEAD --oneline; \
	fi

.PHONY: production-releases
production-releases: ## List recent production releases with commit info
	@echo "Recent production releases:"
	@(echo "VERSION|COMMIT|DATE|MESSAGE|STATUS"; \
		git for-each-ref --sort=-v:refname \
			--format='%(refname:short) %(if)%(*objectname)%(then)%(*objectname:short)%(else)%(objectname:short)%(end)' \
			'refs/tags/v*' | head -10 | while IFS=' ' read -r tag commit; do \
			commit_date=$$(git log -1 --format='%cs' "$$commit" 2>/dev/null || echo "unknown"); \
			commit_msg=$$(git log -1 --format='%s' "$$commit" 2>/dev/null || echo "(commit not found)"); \
			if git merge-base --is-ancestor "$$commit" HEAD 2>/dev/null; then \
				status=""; \
			else \
				status="⚠ orphaned"; \
			fi; \
			echo "$$tag|$$commit|$$commit_date|$$commit_msg|$$status"; \
		done) | column -t -s '|' || echo "No releases yet"

.PHONY: production-compare
production-compare: ## Compare staging (main) vs production (latest tag)
	@latest_tag=$$(git describe --tags --abbrev=0 2>/dev/null); \
	if [ -z "$$latest_tag" ]; then \
		echo "No production version yet. All staging commits:"; \
		git log origin/main --oneline | head -20; \
	else \
		echo "Changes in staging not yet in production ($$latest_tag):"; \
		git log $$latest_tag..origin/main --oneline; \
	fi

# Helper target to calculate next version
.PHONY: bump-version
bump-version:
	@current=$$(git tag -l 'v*' --sort=-v:refname | head -1 | sed 's/^v//'); \
	if [ -z "$$current" ]; then \
		if [ "$(BUMP)" = "patch" ]; then echo "0.1.0"; \
		elif [ "$(BUMP)" = "minor" ]; then echo "0.1.0"; \
		elif [ "$(BUMP)" = "major" ]; then echo "1.0.0"; \
		fi; \
		exit 0; \
	fi; \
	IFS='.' read -r major minor patch <<< "$$current"; \
	if [ "$(BUMP)" = "patch" ]; then echo "$$major.$$minor.$$((patch + 1))"; \
	elif [ "$(BUMP)" = "minor" ]; then echo "$$major.$$((minor + 1)).0"; \
	elif [ "$(BUMP)" = "major" ]; then echo "$$((major + 1)).0.0"; \
	fi

.PHONY: next-patch
next-patch:
	@$(MAKE) bump-version BUMP=patch

.PHONY: next-minor
next-minor:
	@$(MAKE) bump-version BUMP=minor

.PHONY: next-major
next-major:
	@$(MAKE) bump-version BUMP=major

.PHONY: deploy-production
deploy-production: ## Deploy to production (requires VERSION=x.y.z, optional REVISION=commit)
	@if [ -z "$(VERSION)" ]; then \
		echo "❌ Error: VERSION required"; \
		echo ""; \
		echo "Usage:"; \
		echo "  make deploy-production VERSION=1.0.0                    # Deploy current HEAD"; \
		echo "  make deploy-production VERSION=1.0.0 REVISION=abc1234   # Deploy specific commit"; \
		echo "  make deploy-production-patch                            # Auto-increment patch"; \
		echo "  make deploy-production-minor                            # Auto-increment minor"; \
		echo "  make deploy-production-major                            # Auto-increment major"; \
		echo ""; \
		exit 1; \
	fi
	@REVISION="$(if $(REVISION),$(REVISION),HEAD)"; \
	echo "🚀 Deploying version v$(VERSION) to production..."; \
	echo ""; \
	commit_hash=$$(git rev-parse --short $$REVISION 2>/dev/null); \
	if [ -z "$$commit_hash" ]; then \
		echo "❌ Error: Invalid revision '$$REVISION'"; \
		exit 1; \
	fi; \
	commit_msg=$$(git log -1 --format=%s $$REVISION); \
	echo "📝 Tagging commit: $$commit_hash - $$commit_msg"; \
	echo ""; \
	echo "This will:"; \
	echo "  1. Create git tag v$(VERSION) at $$commit_hash"; \
	echo "  2. Push tag to GitHub"; \
	echo "  3. Trigger Cloud Build (backend)"; \
	echo "  4. Trigger GitHub Actions (portal)"; \
	echo ""; \
	latest=$$(git describe --tags --abbrev=0 2>/dev/null); \
	if [ -n "$$latest" ]; then \
		echo "📊 Changes since $$latest:"; \
		git log $$latest..$$REVISION --oneline | head -10; \
		echo ""; \
	fi; \
	read -p "⚠️  Proceed with production deployment v$(VERSION)? [y/N] " confirm && [ "$$confirm" = "y" ] || exit 1; \
	if git rev-parse "v$(VERSION)" >/dev/null 2>&1; then \
		echo "❌ Error: Tag v$(VERSION) already exists"; \
		exit 1; \
	fi; \
	git tag -a "v$(VERSION)" $$REVISION -m "Production release v$(VERSION)"; \
	git push origin "v$(VERSION)"; \
	echo ""; \
	echo "✅ Tag v$(VERSION) created at $$commit_hash and pushed"; \
	echo "🔄 Cloud Build and GitHub Actions will deploy shortly"; \
	echo ""; \
	echo "Monitor deployment:"; \
	echo "  Backend:  https://console.cloud.google.com/cloud-build/builds"; \
	echo "  Portal:   https://github.com/arqe-io/arqe/actions"

.PHONY: deploy-production-patch
deploy-production-patch: ## Deploy to production with auto-incremented patch version
	@next_version=$$($(MAKE) --no-print-directory next-patch); \
	$(MAKE) --no-print-directory deploy-production VERSION=$$next_version $(if $(REVISION),REVISION=$(REVISION))

.PHONY: deploy-production-minor
deploy-production-minor: ## Deploy to production with auto-incremented minor version
	@next_version=$$($(MAKE) --no-print-directory next-minor); \
	$(MAKE) --no-print-directory deploy-production VERSION=$$next_version $(if $(REVISION),REVISION=$(REVISION))

.PHONY: deploy-production-major
deploy-production-major: ## Deploy to production with auto-incremented major version
	@next_version=$$($(MAKE) --no-print-directory next-major); \
	$(MAKE) --no-print-directory deploy-production VERSION=$$next_version $(if $(REVISION),REVISION=$(REVISION))
