#!/bin/bash
# Helper script to ensure Cloud SQL Proxy is running
# Usage: source scripts/ensure-proxy.sh

# Configuration
PROJECT_ID="ethereal-anvil-459212-h3"
INSTANCE_NAME="staging-cloudsql"
REGION="europe-west1"
PORT="${DB_PROXY_PORT:-5433}"

# Function to check if proxy is running
is_proxy_running() {
    if [ -f /tmp/cloud-sql-proxy.pid ]; then
        PID=$(cat /tmp/cloud-sql-proxy.pid)
        if ps -p $PID > /dev/null 2>&1; then
            return 0  # Proxy is running
        else
            rm -f /tmp/cloud-sql-proxy.pid  # Clean up stale PID file
            return 1  # Proxy not running
        fi
    fi
    return 1  # No PID file, proxy not running
}

# Function to start proxy if not running
ensure_proxy_running() {
    if is_proxy_running; then
        echo "Cloud SQL Proxy already running on port $PORT"
        return 0
    fi

    echo "Starting Cloud SQL Proxy with service account impersonation..."

    # Check if port is in use by something else
    if lsof -Pi :$PORT -sTCP:LISTEN -t >/dev/null 2>&1; then
        echo "ERROR: Port $PORT is in use by another process" >&2
        return 1
    fi

    # Verify impersonation is set up
    if ! gcloud config get-value auth/impersonate_service_account > /dev/null 2>&1; then
        echo "Setting up service account impersonation..."
        gcloud config set auth/impersonate_service_account db-proxy@ethereal-anvil-459212-h3.iam.gserviceaccount.com
    fi

    # Start proxy with service account impersonation
    cloud-sql-proxy \
        --auto-iam-authn \
        --port=$PORT \
        "$PROJECT_ID:$REGION:$INSTANCE_NAME" &

    PROXY_PID=$!
    echo $PROXY_PID > /tmp/cloud-sql-proxy.pid

    # Wait for proxy to be ready
    sleep 3

    # Test connection
    if pg_isready -h localhost -p $PORT > /dev/null 2>&1; then
        echo "Cloud SQL Proxy ready on port $PORT with service account authentication"
        return 0
    else
        echo "ERROR: Failed to start Cloud SQL Proxy" >&2
        kill $PROXY_PID 2>/dev/null || true
        rm -f /tmp/cloud-sql-proxy.pid
        return 1
    fi
}

# Export functions for use in Makefile
export -f is_proxy_running
export -f ensure_proxy_running
