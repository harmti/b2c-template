#!/bin/bash
set -e

PROXY_VERSION="2.18.2"
OS=$(uname -s | tr '[:upper:]' '[:lower:]')
ARCH=$(uname -m)

if [ "$ARCH" = "x86_64" ]; then
    ARCH="amd64"
elif [ "$ARCH" = "aarch64" ]; then
    ARCH="arm64"
fi

PROXY_URL="https://storage.googleapis.com/cloud-sql-connectors/cloud-sql-proxy/v${PROXY_VERSION}/cloud-sql-proxy.${OS}.${ARCH}"

echo "Downloading Cloud SQL Proxy v${PROXY_VERSION}..."
curl -o /tmp/cloud-sql-proxy "$PROXY_URL"
chmod +x /tmp/cloud-sql-proxy

echo "Installing to ~/.local/bin/..."
mkdir -p ~/.local/bin
mv /tmp/cloud-sql-proxy ~/.local/bin/cloud-sql-proxy

echo "Cloud SQL Proxy v2 installed successfully"
cloud-sql-proxy --version
