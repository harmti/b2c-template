import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Protocol
from uuid import UUID

from psycopg import AsyncConnection


# Protocol for entities with timestamp attributes
class HasTimestamps(Protocol):
    created_at: datetime
    updated_at: datetime


def generate_test_user_data(suffix: str) -> Dict[str, Any]:
    """Generates a dictionary of unique user data for testing."""
    return {
        "clerk_id": f"clerk-{suffix}-{uuid.uuid4().hex[:8]}",
        "email": f"test-{suffix}-{uuid.uuid4().hex[:8]}@example.com",
        "first_name": f"Test-{suffix}",
        "last_name": f"User-{suffix}",
        "email_verified": True,
        "image_url": f"http://example.com/image-{suffix}.png",
        "last_sign_in_at": None,  # Or datetime.now(timezone.utc) if needed by default
    }


def generate_test_company_data(suffix: str, user_id: uuid.UUID) -> Dict[str, Any]:
    """Legacy function - not used in B2C version (companies removed)."""
    return {
        "name": f"TestCorp-{suffix}-{uuid.uuid4().hex[:6]}",
        "business_id": f"FI-BID-{suffix}-{uuid.uuid4().hex[:6]}",
        "user_id": user_id,
    }


def assert_timestamps(entity: HasTimestamps, entity_name: str = "entity") -> None:
    """
    Asserts standard timestamp fields for an entity.
    Checks that created_at and updated_at are datetime objects and updated_at >= created_at.
    """
    assert isinstance(entity.created_at, datetime), f"{entity_name}.created_at should be a datetime object"
    assert isinstance(entity.updated_at, datetime), f"{entity_name}.updated_at should be a datetime object"

    # Ensure timestamps are timezone-aware if that's the standard (or convert/compare consistently)
    # For now, assuming they are comparable directly or both naive/aware with same timezone
    assert entity.updated_at >= entity.created_at, (
        f"{entity_name}.updated_at ({entity.updated_at}) should be >= created_at ({entity.created_at})"
    )

    # Optional: Check for timezone awareness if it's a strict requirement
    # if entity.created_at.tzinfo is None or entity.created_at.tzinfo.utcoffset(entity.created_at) is None:
    #     warnings.warn(f"{entity_name}.created_at is timezone-naive. Consider using timezone-aware datetimes.")
    # if entity.updated_at.tzinfo is None or entity.updated_at.tzinfo.utcoffset(entity.updated_at) is None:
    #     warnings.warn(f"{entity_name}.updated_at is timezone-naive. Consider using timezone-aware datetimes.")


async def batch_insert_electricity_consumption_with_json(
    conn: AsyncConnection, records: List[Dict[str, Any]], upload_id: UUID
) -> Optional[int]:
    """
    Utility function to properly serialize records for batch_insert_electricity_consumption.
    This handles the JSON serialization correctly for PostgreSQL.

    Args:
        conn: Database connection
        records: List of electricity consumption records
        upload_id: UUID of the upload

    Returns:
        Number of records inserted or None if error
    """
    from packages.db_api.db_api.dbapi import batch_insert_electricity_consumption

    # Convert records to JSON string
    records_json = json.dumps(records)

    # Call the original function with properly serialized JSON
    return await batch_insert_electricity_consumption(conn, records_json, upload_id)
