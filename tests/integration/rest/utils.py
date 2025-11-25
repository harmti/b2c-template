"""
Utility functions for REST API testing.
"""

import logging
import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from psycopg import AsyncConnection

# Assuming db_api.dbapi contains your generated functions and dataclasses
from db_api import dbapi

# Specifically import the User dataclass for type hinting and return types
from db_api.dbapi import User as DbUser

logger = logging.getLogger(__name__)
logger.setLevel(logging.WARNING)  # Set to WARNING level to reduce verbosity


def generate_random_email() -> str:
    """Generate a random email for testing."""
    return f"test-{uuid.uuid4()}@example.com"


def generate_user_payload(
    clerk_id: Optional[str] = None,
    email: Optional[str] = None,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    email_verified: bool = True,
) -> Dict[str, Any]:
    """Generate a payload for user creation tests."""
    random_id = str(uuid.uuid4())
    return {
        "clerk_id": clerk_id or f"clerk_{random_id}",
        "email": email or f"user-{random_id}@example.com",
        "first_name": first_name or "Test",
        "last_name": last_name or "User",
        "email_verified": email_verified,
    }


def validate_response_timestamps(data: Dict[str, Any]) -> bool:
    """Validate that timestamps in a response are properly formatted."""
    timestamp_fields = ["created_at", "updated_at", "expires_at", "last_sign_in_at"]

    for field in timestamp_fields:
        if field in data:
            # Try to parse the timestamp
            try:
                # If it's already a datetime object, it's valid
                if isinstance(data[field], datetime):
                    continue

                # Otherwise, try to parse it as a string
                datetime.fromisoformat(data[field].replace("Z", "+00:00"))
            except (ValueError, TypeError, AttributeError):
                return False

    return True


async def create_db_user(
    conn: AsyncConnection,
    clerk_id: str,
    email: Optional[str] = None,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    email_verified: Optional[bool] = True,
) -> Optional[DbUser]:
    """
    Creates a user in the database using db_api.create_user.
    Returns the full DbUser object.
    """
    logger.info(f"Attempting to create user with clerk_id: {clerk_id}")
    created_user = await dbapi.create_user(
        conn,
        clerk_id=clerk_id,
        email=email or f"{clerk_id}@example.com",  # Default email if not provided
        first_name=first_name or "Test",
        last_name=last_name or "User",
        email_verified=email_verified,
    )
    if created_user:
        logger.info(f"Successfully created user: {created_user.id}")
        return created_user
    logger.warning(f"Failed to create user for clerk_id: {clerk_id}")
    return None


# Placeholder for other utilities, e.g., for response validation
def validate_response_status(response, expected_status: int):
    assert response.status_code == expected_status, (
        f"Expected status {expected_status}, got {response.status_code}. Response: {response.text}"
    )


def validate_response_json_structure(response_json: Dict[str, Any], expected_keys: list[str]):
    for key in expected_keys:
        assert key in response_json, f"Expected key '{key}' not found in response JSON."
