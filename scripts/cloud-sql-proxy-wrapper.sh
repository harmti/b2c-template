#!/bin/bash
set -e

# Configuration
PROJECT_ID="ethereal-anvil-459212-h3"
INSTANCE_NAME="staging-cloudsql"
REGION="europe-west1"
PORT="${DB_PROXY_PORT:-5433}"
CONNECTION_NAME="$PROJECT_ID:$REGION:$INSTANCE_NAME"

# Check for existing proxy
if lsof -Pi :$PORT -sTCP:LISTEN -t >/dev/null 2>&1; then
    echo "Port $PORT already in use. Proxy might be running."
    exit 1
fi

# Check gcloud authentication status
echo "Checking gcloud authentication..."
if ! gcloud auth print-access-token >/dev/null 2>&1; then
    echo ""
    echo "❌ gcloud authentication required"
    echo ""
    echo "Your gcloud credentials have expired or are not set up."
    echo "Please authenticate with:"
    echo ""
    echo "  gcloud auth login"
    echo ""
    echo "Then retry: make sql-proxy-staging-start"
    exit 1
fi

# Verify access to Cloud SQL instance
echo "Verifying access to Cloud SQL instance..."
if ! gcloud sql instances describe "$INSTANCE_NAME" --project="$PROJECT_ID" >/dev/null 2>&1; then
    echo ""
    echo "❌ Cannot access Cloud SQL instance $INSTANCE_NAME"
    echo ""
    echo "Possible reasons:"
    echo "  1. Instance does not exist"
    echo "  2. You don't have Cloud SQL Client permissions"
    echo "  3. Wrong GCP project"
    echo ""
    echo "Current project: $(gcloud config get-value project 2>/dev/null)"
    echo "Required instance: $CONNECTION_NAME"
    echo ""
    echo "To grant yourself access, ask an admin to run:"
    echo "  gcloud projects add-iam-policy-binding $PROJECT_ID \\"
    echo "    --member='user:YOUR_EMAIL' \\"
    echo "    --role='roles/cloudsql.client'"
    exit 1
fi

# Start Cloud SQL Proxy v2 with password authentication
echo "Starting Cloud SQL Proxy v2 on port $PORT..."
cloud-sql-proxy \
    --port=$PORT \
    "$CONNECTION_NAME" > /tmp/cloud-sql-proxy.log 2>&1 &

PROXY_PID=$!
echo "Cloud SQL Proxy started with PID $PROXY_PID"

# Save PID for cleanup
echo $PROXY_PID > /tmp/cloud-sql-proxy.pid

# Wait for proxy to be ready
echo "Waiting for proxy to be ready..."
sleep 3

# Test connection
if pg_isready -h localhost -p $PORT >/dev/null 2>&1; then
    echo "✅ Proxy is ready for connections on localhost:$PORT"
    echo ""
    echo "Use 'make sql-proxy-staging-status' to check status"
    echo "Use 'make sql-proxy-staging-stop' to stop the proxy"
else
    echo "❌ Failed to start proxy"
    echo ""
    echo "Error from cloud-sql-proxy:"
    cat /tmp/cloud-sql-proxy.log
    echo ""
    echo "Full logs: tail -f /tmp/cloud-sql-proxy.log"
    kill $PROXY_PID 2>/dev/null || true
    rm /tmp/cloud-sql-proxy.pid 2>/dev/null || true
    exit 1
fi
