# Arqe CI/CD Workflows

This document describes the continuous integration and deployment (CI/CD) workflows set up for the Arqe project using GitHub Actions.

## Overview

The project uses GitHub Actions for automated testing and deployment:

1. **CI Pipeline (`ci.yml`)**: Runs on all pull requests and pushes to the `main` and `develop` branches. Performs linting and testing.
2. **Deployment Pipeline (`deploy.yml`)**: Runs only when code is pushed to the `main` branch. Deploys the REST API to Google Cloud Run and the Portal to Vercel.

## CI Workflow

The continuous integration workflow consists of several jobs:

### 1. Linting

Checks code quality in both Python (REST API) and JavaScript/TypeScript (Portal):

- **Python Linting**: Uses `flake8` to check Python code style
- **JavaScript Linting**: Uses ESLint to check Portal code style
- **Dockerfile Linting**: Uses `hadolint` to check the `rest/Dockerfile`.

### 2. Build Docker Image (Validation)

- Builds the production Docker image (`arqe-rest-prod:latest`) using `rest/Dockerfile` with the project root as context.
- This validates the Dockerfile and ensures the image builds correctly with generated artifacts (like `dbapi.py`).
- The image is built but not pushed at this stage.

### 2. Database API Testing

Tests the generated database API:

- Spins up a PostgreSQL container
- Generates the combined schema, functions, and database API
- Runs `test-db` to verify the database API works correctly

### 3. REST API Testing

Tests the REST API endpoints:

- Spins up a PostgreSQL container
- Sets test environment variables
- Runs pytest to verify the REST API behavior

### 5. System Testing

- Runs after the production Docker image is successfully built.
- Executes system tests located in `tests/system/`.
- Uses `testcontainers-python` to spin up the production REST API image (`arqe-rest-prod:latest`) and a PostgreSQL container.
- Tests end-to-end functionality in a containerized environment.
- Requires access to the Docker daemon on the runner.

### 4. Portal Testing

Tests the Portal frontend:

- Sets up testing environment variables
- Runs frontend tests

## Deployment Workflow

The deployment workflow is triggered when changes are pushed to the `main` branch:

### 1. REST API Deployment

Deploys the REST API as a containerized service to Google Cloud Run:

1. Authenticates with Google Cloud using Workload Identity Federation.
2. Builds the production Docker image (`rest/Dockerfile`, project root context).
3. Pushes the image to Google Artifact Registry (tagged with `latest` and Git SHA).
4. Deploys the image revision to Cloud Run using the `google-github-actions/deploy-cloudrun` action, configuring necessary environment variables.

### 2. Portal Deployment

Deploys the Portal to Vercel:

1. Checks out the code and sets up Node.js
2. Configures production environment variables
3. Deploys to Vercel using the Vercel GitHub Action

## Required Secrets

The following secrets need to be configured in your GitHub repository settings:

### Google Cloud Secrets (for REST API Deployment)
- `GCP_WORKLOAD_IDENTITY_PROVIDER`: Workload Identity Provider resource name.
- `GCP_SERVICE_ACCOUNT`: Service Account email for WIF.
- `GCP_PROJECT`: Google Cloud project ID
- `GCP_REGION`: GCP region for Artifact Registry and Cloud Run (e.g., `us-central1`).

### Database Secrets
- `PROD_DATABASE_URL`: URL for the production database

### Clerk Authentication Secrets
- `CLERK_SECRET_KEY`: Secret key for Clerk authentication
- `CLERK_PUBLISHABLE_KEY`: Public key for Clerk authentication
- `CLERK_TEST_SECRET`: (Optional) Secret key used only for running CI tests if needed.

### Vercel Deployment Secrets
- `VERCEL_TOKEN`: Vercel API token
- `VERCEL_ORG_ID`: Vercel organization ID
- `VERCEL_PROJECT_ID`: Vercel project ID
- `PROD_API_URL`: Production API URL for the frontend

## Setting Up GitHub Secrets

To set up these secrets:

1. Go to your GitHub repository
2. Navigate to Settings > Secrets and variables > Actions
3. Click "New repository secret"
4. Add each of the secrets listed above

## Workflow Files

The workflow files are stored in the `.github/workflows/` directory:

- `ci.yml`: Continuous integration workflow
- `deploy.yml`: Deployment workflow

## Monitoring Workflows

You can monitor the status of workflow runs:

1. Go to your GitHub repository
2. Click on the "Actions" tab
3. View the list of workflow runs
4. Click on a specific run to see detailed logs and results

## Troubleshooting

### Failed Deployments

If a deployment fails, check:

1. Secret values are correctly set up in GitHub
2. Service configurations are correct (e.g., port settings, environment variables)
3. The workflow logs for specific error messages

### Permission Issues

If you encounter Google Cloud permission issues:

1. Ensure the service account has the necessary roles:
   - `roles/run.admin` - For Cloud Run management
   - `roles/storage.admin` - For Container Registry access
   - `roles/iam.serviceAccountUser` - For service account impersonation
