import httpx
import pytest
from auth_helpers import create_mock_user_claims_header


@pytest.mark.asyncio
async def test_get_users_me_unauthenticated(rest_api_service: str, async_http_client: httpx.AsyncClient):
    """Tests that accessing /users/me without authentication returns 401."""
    url = f"{rest_api_service}/api/v1/users/me"
    response = await async_http_client.get(url)
    assert response.status_code == 401
    # Optionally, assert the content of the response body for unauthenticated error
    # For example, if it includes a specific error message or code:
    # data = response.json()
    # assert data["detail"] == "Not authenticated" or a similar message


@pytest.mark.asyncio
async def test_get_users_me_authenticated(rest_api_service: str, async_http_client: httpx.AsyncClient):
    """
    Tests that accessing /users/me with mock authentication returns 200
    and the correct user details.
    """
    user_id = "user_test_get_me_123"
    first_name = "GetMe"
    last_name = "Tester"
    email = "getme.tester@example.com"

    auth_header = create_mock_user_claims_header(
        user_id=user_id, first_name=first_name, last_name=last_name, email_address=email, email_verified=True
    )

    url = f"{rest_api_service}/api/v1/users/me"
    response = await async_http_client.get(url, headers=auth_header)

    assert response.status_code == 200
    user_data = response.json()

    # Check that the returned data matches the mock claims where applicable
    # The Pydantic User schema might not have all claim fields
    # ('sub' from claims is 'clerk_id' in DB and maybe just 'id' in User schema)
    assert user_data["clerk_id"] == user_id
    assert user_data["first_name"] == first_name
    assert user_data["last_name"] == last_name
    assert user_data["email"] == email
    assert user_data["email_verified"] is True
    assert "id" in user_data  # Should have an internal UUID id


@pytest.mark.asyncio
async def test_get_users_me_with_minimal_profile(rest_api_service: str, async_http_client: httpx.AsyncClient):
    """Tests that a user with minimal profile information can still be authenticated and retrieved."""
    user_id = "user_test_minimal_profile_123"

    # Create a user with minimal profile - only user_id and email
    auth_header = create_mock_user_claims_header(
        user_id=user_id,
        first_name=None,  # No first name
        last_name=None,  # No last name
        email_address="minimal.user@example.com",
        email_verified=True,
    )

    url = f"{rest_api_service}/api/v1/users/me"
    response = await async_http_client.get(url, headers=auth_header)

    assert response.status_code == 200
    user_data = response.json()

    # Verify the user was created with the minimal information
    assert user_data["clerk_id"] == user_id
    assert user_data["email"] == "minimal.user@example.com"
    assert user_data["email_verified"] is True
    assert "id" in user_data

    # First and last name should be null or default values depending on the implementation
    # Just check they exist in the response
    assert "first_name" in user_data
    assert "last_name" in user_data


@pytest.mark.asyncio
async def test_get_users_me_with_unverified_email(rest_api_service: str, async_http_client: httpx.AsyncClient):
    """Tests that a user with an unverified email can still be authenticated and retrieved."""
    user_id = "user_test_unverified_email_123"

    auth_header = create_mock_user_claims_header(
        user_id=user_id,
        first_name="Unverified",
        last_name="User",
        email_address="unverified.user@example.com",
        email_verified=False,  # Unverified email
    )

    url = f"{rest_api_service}/api/v1/users/me"
    response = await async_http_client.get(url, headers=auth_header)

    assert response.status_code == 200
    user_data = response.json()

    # Verify the user was created with the unverified email
    assert user_data["clerk_id"] == user_id
    assert user_data["email"] == "unverified.user@example.com"
    assert user_data["email_verified"] is False
    assert "id" in user_data
