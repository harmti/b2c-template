from datetime import datetime
from typing import List, Optional
from uuid import UUID

from psycopg import AsyncConnection  # Use AsyncConnection for type hint

from db_api.dbapi import (
    User as DbUser,  # Import the dataclass used by db_api
)

# Import generated functions and types from db_api
from db_api.dbapi import (
    create_user as db_create_user,
)
from db_api.dbapi import (
    delete_user as db_delete_user,
)
from db_api.dbapi import (
    get_user_by_clerk_id as db_get_user_by_clerk_id,
)
from db_api.dbapi import (
    get_user_by_id as db_get_user_by_id,
)
from db_api.dbapi import (
    get_users as db_get_users,
)
from db_api.dbapi import (
    update_user as db_update_user,
)

# --- User DB Query Functions ---


async def get_or_create_user(
    conn: AsyncConnection,
    clerk_id: str,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    email: Optional[str] = None,
    email_verified: Optional[bool] = None,
) -> DbUser:
    """
    Gets a user by clerk_id, creating them if they don't exist,
    or updating their information if they do and new details are provided.
    Returns the DbUser dataclass instance.
    """
    existing_user = await db_get_user_by_clerk_id(conn, clerk_id=clerk_id)

    if existing_user:
        # User exists, potentially update their info if new details are provided
        if (
            (first_name is not None and first_name != existing_user.first_name)
            or (last_name is not None and last_name != existing_user.last_name)
            or (email is not None and email != existing_user.email)
            or (email_verified is not None and email_verified != existing_user.email_verified)
        ):
            updated_user = await db_update_user(
                conn,
                acting_user_id=existing_user.id,  # User updating themselves
                id=existing_user.id,
                first_name=first_name if first_name is not None else existing_user.first_name,
                last_name=last_name if last_name is not None else existing_user.last_name,
                email=email if email is not None else existing_user.email,
                email_verified=email_verified if email_verified is not None else existing_user.email_verified,
            )
            if updated_user:
                return updated_user
            print(f"Failed to update user {existing_user.id}, returning existing data.")
        return existing_user

    # User does not exist, proceed to create
    new_user_params = {"clerk_id": clerk_id}
    if first_name is not None:
        new_user_params["first_name"] = first_name
    if last_name is not None:
        new_user_params["last_name"] = last_name
    if email is not None:
        new_user_params["email"] = email
    if email_verified is not None:
        new_user_params["email_verified"] = email_verified

    created_user = await db_create_user(conn, **new_user_params)

    if created_user:
        return created_user
    else:
        # This case should ideally not be reached if db_create_user is robust
        # (e.g., handles conflicts by returning existing or raises)
        # Or if the user was created by a concurrent request between the get_user_by_clerk_id and this create_user call.
        # Attempt a final fetch, as the user might exist now due to a race condition.
        final_check_user = await db_get_user_by_clerk_id(conn, clerk_id=clerk_id)
        if final_check_user:
            return final_check_user
        raise Exception(f"Failed to create or retrieve user for clerk_id: {clerk_id}")


async def get_user_by_id(conn: AsyncConnection, user_id: UUID) -> Optional[DbUser]:
    """Gets a user by their internal UUID. Returns DbUser or None."""
    user = await db_get_user_by_id(conn, id=user_id)
    return user


async def get_all_users(conn: AsyncConnection) -> List[DbUser]:
    """Gets all non-deleted users. Returns a list of DbUser."""
    users = await db_get_users(conn)
    return users


async def update_user_details(
    conn: AsyncConnection,
    acting_user_id: UUID,
    user_id: UUID,
    email: Optional[str] = None,
    email_verified: Optional[bool] = None,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    last_sign_in_at: Optional[datetime] = None,
) -> Optional[DbUser]:
    """Updates user details. User can only update themselves. Returns updated DbUser or None."""
    updated_user = await db_update_user(
        conn,
        acting_user_id=acting_user_id,
        id=user_id,
        email=email,
        email_verified=email_verified,
        first_name=first_name,
        last_name=last_name,
        last_sign_in_at=last_sign_in_at,
    )
    return updated_user


async def mark_user_deleted(conn: AsyncConnection, acting_user_id: UUID, user_id: UUID) -> bool:
    """Marks a user as deleted. User can only delete themselves. Returns True if successful."""
    # db_delete_user is expected to return the ID of the deleted user or similar confirmation
    # Adjust based on the actual return type of your generated db_delete_user
    deleted_info = await db_delete_user(conn, acting_user_id=acting_user_id, id=user_id)
    # Assuming db_delete_user returns something non-None/non-empty on success
    return deleted_info is not None


async def is_admin(conn: AsyncConnection, user_id: UUID) -> bool:
    """
    Checks if a user has admin privileges.

    For simplicity in testing, we'll consider users with "admin" in their email as admins.
    In a production B2C application, you would typically have an is_admin flag on the user table
    or a separate admin roles/permissions system.

    Args:
        conn: Database connection
        user_id: The ID of the user to check

    Returns:
        True if the user has admin privileges, False otherwise
    """
    # Get the user by ID
    user = await db_get_user_by_id(conn, id=user_id)

    if not user:
        return False

    # For testing purposes, consider users with "admin" in their email as admins
    if user.email and "admin" in user.email.lower():
        return True

    return False
