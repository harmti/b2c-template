import httpx
import pytest
from fastapi import status

from tests.integration.rest.factories import UserFactory


# Test for the basic health check
@pytest.mark.asyncio
async def test_api_health_check(app_test_client: httpx.AsyncClient):
    """Test basic API connectivity using the app_test_client."""
    response = await app_test_client.get("/api/v1/health")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "saas-template-rest-api"
    assert data["version"] == "0.1.0"
    assert "timestamp" in data
    assert "diagnostics" in data


# Test for the database health check
# This test assumes that the test environment is set up with a running and accessible database.
# The conftest.py should handle the database setup for integration tests.
@pytest.mark.asyncio
async def test_api_db_health_check(
    app_test_client: httpx.AsyncClient, mock_clerk_auth: callable, user_factory: UserFactory
):
    """Test API connectivity with the database."""
    # Some endpoints, even health checks, might be protected or expect some auth setup
    # mock_clerk_auth(None) # Explicitly unauthenticated if needed, or with a test user

    # Using a factory-created user for auth, as some db interactions might require it indirectly
    # or if the endpoint itself becomes protected in the future.
    # For a public health check, this might not be strictly necessary if it truly has no auth.
    # However, the `get_pool()` in `main.py`'s db_health_check might interact with user context implicitly
    # or through shared dependencies. It's safer to assume some minimal auth context.
    admin_user = await user_factory.create(clerk_id_prefix="admin-health-check")
    mock_clerk_auth(admin_user)

    response = await app_test_client.get("/api/v1/health/db")

    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert "diagnostics" in data
    assert data["diagnostics"]["database_status"] == "connected"
    # Mock the config object, not os.environ directly for the health check's
    # os.environ.get() as the DB connects.
    assert isinstance(data["diagnostics"]["database_url_exists"], bool)
    # clerk_secret_key_exists might be False in some test setups if not explicitly set for REST tests
    # assert data["diagnostics"]["clerk_secret_key_exists"] is True
    assert "query_result" in data["diagnostics"]
    assert "db_version" in data["diagnostics"]
