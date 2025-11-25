#!/bin/sh
set -e # Exit immediately if a command exits with a non-zero status.

echo "Entrypoint: Performing environment safety checks..."

# Default to false if not set, to be safe
APP_MOCK_CLERK_AUTH_LOWER=$(echo "${APP_MOCK_CLERK_AUTH:-false}" | tr '[:upper:]' '[:lower:]')

if [ "$APP_MOCK_CLERK_AUTH_LOWER" = "true" ]; then
  echo "Entrypoint: APP_MOCK_CLERK_AUTH is active."
  PRODUCTION_INDICATOR_FOUND=false
  ERROR_MESSAGE=""

  # Check 1: K_SERVICE environment variable (provided by Cloud Run)
  if [ -n "$K_SERVICE" ]; then # If K_SERVICE is set
    K_SERVICE_LOWER=$(echo "$K_SERVICE" | tr '[:upper:]' '[:lower:]')
    if echo "$K_SERVICE_LOWER" | grep -qE -- "(prod|staging)"; then
      PRODUCTION_INDICATOR_FOUND=true
      ERROR_MESSAGE="CRITICAL ERROR: APP_MOCK_CLERK_AUTH is TRUE, but K_SERVICE ('$K_SERVICE') suggests a production/staging environment!"
    fi
  fi

  # Check 2: CLERK_SECRET_KEY format (GCP Secret Manager path)
  # Pattern: projects/{project-id}/secrets/{secret-name}/versions/{version} or projects/{project-number}/secrets/...
  # We are checking if it starts with "projects/" and contains "/secrets/" and "/versions/"
  # This is a common pattern for secrets fetched from GCP Secret Manager.
  if [ "$PRODUCTION_INDICATOR_FOUND" = "false" ] && [ -n "$CLERK_SECRET_KEY" ]; then # If CLERK_SECRET_KEY is set
    if echo "$CLERK_SECRET_KEY" | grep -qE -- "^projects/[^/]+/secrets/[^/]+/versions/[^/]+"; then
      PRODUCTION_INDICATOR_FOUND=true
      ERROR_MESSAGE="CRITICAL ERROR: APP_MOCK_CLERK_AUTH is TRUE, but CLERK_SECRET_KEY format ('$CLERK_SECRET_KEY') suggests a GCP Secret Manager path, indicative of a deployed environment!"
    fi
  fi

  if [ "$PRODUCTION_INDICATOR_FOUND" = "true" ]; then
    echo "$ERROR_MESSAGE" >&2 # Print to stderr
    echo "Entrypoint: Refusing to start with mock authentication in a production-like environment." >&2
    exit 1
  fi
  echo "Entrypoint: Proceeding with mock authentication (environment does not appear to be production/staging based on K_SERVICE or CLERK_SECRET_KEY format)."
else
  echo "Entrypoint: APP_MOCK_CLERK_AUTH is not active or not 'true'. Standard authentication will be used."
fi

echo "Entrypoint: Safety checks passed. Starting application..."
# Execute the command passed to the entrypoint (e.g., uvicorn ...)
exec "$@"
