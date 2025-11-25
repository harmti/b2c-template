#!/bin/bash
set -e

# Production Cloud SQL Proxy Wrapper
# Starts a proxy connection to the production Cloud SQL instance

# Configuration
PROJECT_ID="ethereal-anvil-459212-h3"
INSTANCE_NAME="production-cloudsql"
REGION="europe-west1"
PORT="${PRODUCTION_DB_PROXY_PORT:-5434}"
PID_FILE="/tmp/cloud-sql-proxy-production.pid"
LOG_FILE="/tmp/cloud-sql-proxy-production.log"

# Color codes for output
RED='\033[0;31m'
YELLOW='\033[1;33m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Function to check authentication
check_auth() {
    echo "Checking GCP authentication..."
    if ! gcloud auth application-default print-access-token > /dev/null 2>&1; then
        echo -e "${RED}❌ Not authenticated with GCP${NC}"
        echo ""
        echo -e "${BLUE}Please authenticate to continue:${NC}"
        echo "  gcloud auth application-default login"
        echo ""
        echo "This will open a browser for authentication."
        echo ""
        read -p "Would you like to authenticate now? [y/N] " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            echo ""
            echo "Opening browser for authentication..."
            gcloud auth application-default login
            echo ""
            echo -e "${GREEN}✓ Authentication successful${NC}"
        else
            echo ""
            echo -e "${RED}Cannot proceed without authentication${NC}"
            exit 1
        fi
    else
        echo -e "${GREEN}✓ Already authenticated${NC}"
    fi
}

# Check authentication before starting
check_auth

# Check for existing proxy
if lsof -Pi :$PORT -sTCP:LISTEN -t >/dev/null 2>&1; then
    echo -e "${YELLOW}Port $PORT already in use.${NC}"
    if [ -f "$PID_FILE" ]; then
        EXISTING_PID=$(cat "$PID_FILE")
        if ps -p "$EXISTING_PID" > /dev/null 2>&1; then
            echo -e "${GREEN}Production proxy already running with PID $EXISTING_PID${NC}"
            exit 0
        fi
    fi
    echo -e "${RED}Port in use but PID file missing. Please check manually.${NC}"
    exit 1
fi

# Warning for production access
echo -e "${YELLOW}========================================${NC}"
echo -e "${YELLOW}  PRODUCTION DATABASE PROXY${NC}"
echo -e "${YELLOW}========================================${NC}"
echo -e "${YELLOW}Starting proxy to PRODUCTION database${NC}"
echo -e "${YELLOW}Instance: $PROJECT_ID:$REGION:$INSTANCE_NAME${NC}"
echo -e "${YELLOW}Port: $PORT${NC}"
echo ""
echo -e "${RED}⚠️  WARNING: This connects to production!${NC}"
echo -e "${RED}⚠️  Use read-only queries when possible${NC}"
echo ""

# Start Cloud SQL Proxy v2
echo "Starting Cloud SQL Proxy..."
cloud-sql-proxy \
    --port=$PORT \
    "$PROJECT_ID:$REGION:$INSTANCE_NAME" \
    > "$LOG_FILE" 2>&1 &

PROXY_PID=$!
echo "$PROXY_PID" > "$PID_FILE"

# Wait for proxy to be ready
echo "Waiting for proxy to initialize..."
sleep 3

# Test connection
if pg_isready -h localhost -p $PORT > /dev/null 2>&1; then
    echo -e "${GREEN}✓ Production proxy ready on localhost:$PORT${NC}"
    echo "PID: $PROXY_PID"
    echo "Logs: $LOG_FILE"
    echo ""
    echo "To stop: make sql-proxy-production-stop"
else
    echo -e "${RED}✗ Failed to start proxy${NC}"
    cat "$LOG_FILE"
    kill "$PROXY_PID" 2>/dev/null || true
    rm "$PID_FILE" 2>/dev/null || true
    exit 1
fi
