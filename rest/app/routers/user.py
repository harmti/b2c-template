from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from psycopg import AsyncConnection

from db_api import dbapi  # Import the dbapi module for direct function access
from db_api.dbapi import User as DbUser  # Import the DB User dataclass

from ..db import user_queries
from ..dependencies.auth import get_current_active_user
from ..dependencies.db import get_db_connection
from ..schemas.user import User  # Import the Pydantic User models for response

router = APIRouter()


@router.get("/me", response_model=User, summary="Get current user")
async def read_users_me(current_user: DbUser = Depends(get_current_active_user)):
    """
    Retrieves the details for the currently authenticated user.

    This endpoint uses the authentication token to identify the user,
    retrieves their data from the database (creating a record if it's their first time),
    and returns the user information.
    The get_current_active_user dependency handles DB interaction and potential errors.
    """
    # The dependency get_current_active_user already fetches or creates the user.
    # It is responsible for its own error handling (e.g., if DB connection fails within dependency).
    # We just need to return it. FastAPI handles the conversion from DbUser
    # to the Pydantic User schema defined in response_model.
    return current_user


@router.get("/{user_id}", response_model=User, summary="Get user by ID")
async def get_user_by_id(
    user_id: UUID,
    current_user: DbUser = Depends(get_current_active_user),
    db: AsyncConnection = Depends(get_db_connection),
):
    """
    Retrieves a specific user by their ID.

    This endpoint is restricted to admin users only.
    Regular users can only access their own information via the /me endpoint.
    """
    # Check if the current user is an admin or the requested user is the current user
    if not await user_queries.is_admin(db, current_user.id) and str(current_user.id) != str(user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to access this user's information"
        )

    # Get the user by ID
    user = await dbapi.get_user_by_id(db, id=user_id)

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"User with ID {user_id} not found")

    return user


@router.get("", response_model=List[User], summary="List all users")
async def list_users(
    current_user: DbUser = Depends(get_current_active_user), db: AsyncConnection = Depends(get_db_connection)
):
    """
    Lists all users in the system.

    This endpoint is restricted to admin users only.
    """
    # Check if the current user is an admin
    if not await user_queries.is_admin(db, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to list all users"
        )

    # Get all users
    users = await dbapi.get_users(db)

    return users
