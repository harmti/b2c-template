from datetime import datetime

import httpx
import pytest


@pytest.mark.asyncio
async def test_000_container_warmup(rest_api_service: str):
    """Warmup test to trigger container startup before actual API tests."""
    # This test runs first (due to name ordering) and bears the container startup cost
    # All subsequent tests will have a warm container
    print(f"Container warmed up at: {rest_api_service}")
    assert rest_api_service is not None
    assert rest_api_service.startswith("http://")
    print("✅ Container is ready for API tests")


@pytest.mark.asyncio
async def test_api_docs_accessible(rest_api_service: str, async_http_client: httpx.AsyncClient):
    """Test that the API documentation endpoint (/docs) is accessible."""
    docs_url = f"{rest_api_service}/docs"
    print(f"Attempting to GET: {docs_url}")
    response = await async_http_client.get(docs_url)
    assert response.status_code == 200, (
        f"Expected 200 OK from /docs, but got {response.status_code}. Response: {response.text[:500]}"
    )
    print("/docs endpoint is accessible.")


@pytest.mark.asyncio
async def test_basic_health_check(rest_api_service: str, async_http_client: httpx.AsyncClient):
    """Test that the basic health check endpoint is accessible and returns OK status."""
    health_url = f"{rest_api_service}/api/v1/health"
    print(f"Attempting to GET: {health_url}")
    response = await async_http_client.get(health_url)
    assert response.status_code == 200, (
        f"Expected 200 OK from /api/v1/health, but got {response.status_code}. Response: {response.text[:500]}"
    )
    data = response.json()
    assert data["status"] == "ok", f"Expected status 'ok', got {data.get('status')}"
    print("Basic health check endpoint is working correctly.")


@pytest.mark.asyncio
async def test_db_health_check(rest_api_service: str, async_http_client: httpx.AsyncClient):
    """Test that the database health check endpoint is accessible and confirms DB connectivity."""
    db_health_url = f"{rest_api_service}/api/v1/health/db"
    print(f"Attempting to GET: {db_health_url}")
    response = await async_http_client.get(db_health_url)
    assert response.status_code == 200, (
        f"Expected 200 OK from /api/v1/health/db, but got {response.status_code}. Response: {response.text[:500]}"
    )
    data = response.json()
    assert data["status"] == "ok", f"Expected status 'ok', got {data.get('status')}"
    assert data["database"] == "connected", f"Expected database 'connected', got {data.get('database')}"
    print("Database health check endpoint is working correctly.")


@pytest.mark.asyncio
async def test_version_endpoint(rest_api_service: str, async_http_client: httpx.AsyncClient):
    """Test the dedicated version endpoint returns proper version information."""
    version_url = f"{rest_api_service}/api/v1/version"
    print(f"Attempting to GET: {version_url}")
    response = await async_http_client.get(version_url)
    assert response.status_code == 200, (
        f"Expected 200 OK from /api/v1/version, but got {response.status_code}. Response: {response.text[:500]}"
    )

    data = response.json()

    # Verify required fields exist
    required_fields = [
        "service",
        "version_string",
        "app_version",
        "git_commit_sha",
        "git_commit_sha_short",
        "git_branch",
        "is_production_build",
        "timestamp",
    ]
    for field in required_fields:
        assert field in data, f"Required field '{field}' missing from version response"

    # Verify field types and basic structure
    assert data["service"] == "saas-template-rest-api"
    assert data["app_version"] == "0.1.0"
    assert isinstance(data["git_commit_sha"], str)
    assert isinstance(data["git_commit_sha_short"], str)
    assert isinstance(data["git_branch"], str)
    assert isinstance(data["is_production_build"], bool)
    assert isinstance(data["version_string"], str)

    # Verify short SHA is actually shorter than full SHA (unless both are "unknown")
    if data["git_commit_sha"] != "unknown":
        assert len(data["git_commit_sha_short"]) <= len(data["git_commit_sha"])
        assert len(data["git_commit_sha_short"]) == 8
    else:
        assert data["git_commit_sha_short"] == "unknown"

    # Verify version string format
    assert data["app_version"] in data["version_string"]
    assert data["git_commit_sha_short"] in data["version_string"]
    assert data["git_branch"] in data["version_string"]

    # Verify timestamp format (should be ISO format)
    timestamp_str = data["timestamp"]
    try:
        datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
    except ValueError:
        pytest.fail(f"Timestamp '{timestamp_str}' is not in valid ISO format")

    print(f"Version endpoint working correctly. Version: {data['version_string']}")


@pytest.mark.asyncio
async def test_health_endpoint_includes_version_info(rest_api_service: str, async_http_client: httpx.AsyncClient):
    """Test that the health endpoint includes version information."""
    health_url = f"{rest_api_service}/api/v1/health"
    print(f"Attempting to GET: {health_url}")
    response = await async_http_client.get(health_url)
    assert response.status_code == 200

    data = response.json()

    # Verify basic health check fields still exist
    assert data["status"] == "ok"
    assert data["service"] == "saas-template-rest-api"
    assert data["version"] == "0.1.0"

    # Verify version_info is included
    assert "version_info" in data, "version_info field missing from health response"

    version_info = data["version_info"]
    required_version_fields = [
        "app_version",
        "git_commit_sha",
        "git_commit_sha_short",
        "git_branch",
        "build_timestamp",
        "is_production_build",
    ]
    for field in required_version_fields:
        assert field in version_info, f"Required version field '{field}' missing from health response"

    # Verify types
    assert isinstance(version_info["app_version"], str)
    assert isinstance(version_info["git_commit_sha"], str)
    assert isinstance(version_info["git_commit_sha_short"], str)
    assert isinstance(version_info["git_branch"], str)
    assert isinstance(version_info["is_production_build"], bool)
    # build_timestamp can be None
    assert version_info["build_timestamp"] is None or isinstance(version_info["build_timestamp"], str)

    print(f"Health endpoint includes version info: {version_info['git_commit_sha_short']}@{version_info['git_branch']}")


@pytest.mark.asyncio
async def test_db_health_endpoint_includes_version_info(rest_api_service: str, async_http_client: httpx.AsyncClient):
    """Test that the database health endpoint includes version information."""
    db_health_url = f"{rest_api_service}/api/v1/health/db"
    print(f"Attempting to GET: {db_health_url}")
    response = await async_http_client.get(db_health_url)
    assert response.status_code == 200

    data = response.json()

    # Verify basic health check fields still exist
    assert data["status"] == "ok"
    assert data["service"] == "saas-template-rest-api-database"
    assert data["version"] == "0.1.0"
    assert data["database"] == "connected"

    # Verify version_info is included
    assert "version_info" in data, "version_info field missing from db health response"

    version_info = data["version_info"]
    assert "git_commit_sha" in version_info
    assert "git_branch" in version_info
    assert "is_production_build" in version_info

    print(
        f"DB health endpoint includes version info: {version_info['git_commit_sha_short']}@{version_info['git_branch']}"
    )


@pytest.mark.asyncio
async def test_version_consistency_across_endpoints(rest_api_service: str, async_http_client: httpx.AsyncClient):
    """Test that version information is consistent across all endpoints that provide it."""

    # Get version from all endpoints
    version_response = await async_http_client.get(f"{rest_api_service}/api/v1/version")
    health_response = await async_http_client.get(f"{rest_api_service}/api/v1/health")
    db_health_response = await async_http_client.get(f"{rest_api_service}/api/v1/health/db")

    assert version_response.status_code == 200
    assert health_response.status_code == 200
    assert db_health_response.status_code == 200

    version_data = version_response.json()
    health_data = health_response.json()
    db_health_data = db_health_response.json()

    # Compare version info consistency
    version_from_version_endpoint = version_data
    version_from_health = health_data["version_info"]
    version_from_db_health = db_health_data["version_info"]

    # Key fields that should be identical across all endpoints
    key_fields = ["app_version", "git_commit_sha", "git_commit_sha_short", "git_branch", "is_production_build"]

    for field in key_fields:
        version_value = version_from_version_endpoint[field]
        health_value = version_from_health[field]
        db_health_value = version_from_db_health[field]

        assert version_value == health_value == db_health_value, (
            f"Version field '{field}' inconsistent across endpoints: "
            f"version={version_value}, health={health_value}, db_health={db_health_value}"
        )

    print("Version information is consistent across all endpoints")


@pytest.mark.asyncio
async def test_version_endpoint_unauthenticated_access(rest_api_service: str, async_http_client: httpx.AsyncClient):
    """Test that version endpoints are accessible without authentication (public endpoints)."""
    endpoints_to_test = ["/api/v1/version", "/api/v1/health", "/api/v1/health/db"]

    for endpoint in endpoints_to_test:
        url = f"{rest_api_service}{endpoint}"
        print(f"Testing unauthenticated access to: {url}")
        response = await async_http_client.get(url)
        assert response.status_code == 200, (
            f"Endpoint {endpoint} should be accessible without authentication, "
            f"but got {response.status_code}. Response: {response.text[:500]}"
        )

    print("All version/health endpoints are accessible without authentication")
