# Stage 1: Builder
FROM python:3.12-slim AS builder

# Define SHELL with pipefail for relevant RUN commands
SHELL ["/bin/bash", "-o", "pipefail", "-c"]

WORKDIR /app

# Build arguments for version information
ARG GIT_COMMIT_SHA="unknown"
ARG GIT_BRANCH="unknown"
ARG BUILD_TIMESTAMP=""

# Install git first, as it's needed to clone the sql2pyapi repository
# No, sql2pyapi is not needed if we use the pre-built wheel. Only uv.
# RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*

# Install build tools: uv for Python deps
RUN pip install --no-cache-dir uv==0.7.8

# Copy project structure needed for building 'rest'
# Root pyproject.toml for uv workspace context
COPY pyproject.toml ./

# rest service
COPY rest/pyproject.toml ./rest/
COPY rest/app ./rest/app

# COPY the pre-built db_api wheel from the build context
# The Makefile ensures this is up-to-date.
# Copy the wheel file to /tmp/, preserving its versioned name.
COPY packages/db_api/dist/db_api-*-py3-none-any.whl /tmp/

# Create a virtual environment and install dependencies for 'rest' using uv
# This will install 'rest' and its dependencies, including 'db_api' from the wheel.
# hadolint ignore=DL3003,SC1091
RUN uv venv /app/.venv --seed && \
    . /app/.venv/bin/activate && \
    # Install the versioned wheel from /tmp/
    uv pip install /tmp/db_api-*-py3-none-any.whl && \
    # Remove the [tool.uv.sources] section entirely to avoid conflicts so rest resolves db_api from the wheel
    sed -i '/^\[tool\.uv\.sources\]/,/^$/d' /app/rest/pyproject.toml && \
    # Install 'rest' in editable mode, which will use the db_api and integrations already installed.
    cd /app/rest && uv pip install -e .

# Stage 2: Final image
FROM python:3.12-slim

WORKDIR /app

# Build arguments (passed from Stage 1)
ARG GIT_COMMIT_SHA="unknown"
ARG GIT_BRANCH="unknown"
ARG BUILD_TIMESTAMP=""

# Create a non-root user and group
RUN groupadd --system appuser && useradd --system --gid appuser appuser

# Copy the virtual environment (with installed packages) from the builder stage
COPY --from=builder /app/.venv /.venv

# Copy the 'rest' application code (app directory)
# The 'rest' service itself was installed in editable mode into the venv,
# but its source code (app/*) needs to be present.
COPY --chown=appuser:appuser rest/app ./app

# Copy the entrypoint script and make it executable
COPY rest/entrypoint.sh /app/entrypoint.sh

# Ensure entrypoint is executable and all app files including .venv are owned by appuser
RUN chmod +x /app/entrypoint.sh && \
    chown -R appuser:appuser /app /.venv

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PATH="/.venv/bin:$PATH"
ENV PORT=8080

# Set version information environment variables
ENV GIT_COMMIT_SHA=${GIT_COMMIT_SHA}
ENV GIT_BRANCH=${GIT_BRANCH}
ENV BUILD_TIMESTAMP=${BUILD_TIMESTAMP}

# Switch to the non-root user
USER appuser

# Expose the port the app runs on
EXPOSE 8080

# Set the entrypoint
ENTRYPOINT ["/app/entrypoint.sh"]

# Run the application by explicitly calling the venv python on the uvicorn script
# This CMD will be executed by the entrypoint.sh script (via exec "$@")
CMD ["/.venv/bin/python", "/.venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
