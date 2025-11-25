from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr


# Base model for user properties shared across different operations
class UserBase(BaseModel):
    email: Optional[EmailStr] = None
    email_verified: Optional[bool] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None


# Properties to receive via API on creation (may differ from base)
# For now, we might only need clerk_id from auth, but defining for completeness
class UserCreate(UserBase):
    # Typically, clerk_id comes from auth, not API body
    pass


# Properties to receive via API on update
class UserUpdate(UserBase):
    pass  # Inherits all optional fields from UserBase


# Properties shared by models stored in DB (different from Base)
class UserInDBBase(UserBase):
    id: UUID
    clerk_id: str
    created_at: datetime
    updated_at: datetime
    last_sign_in_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)  # Enable ORM mode (or mapping from other objects like dataclasses)


# Additional properties to return via API
class User(UserInDBBase):
    pass


# Additional properties stored in DB
class UserInDB(UserInDBBase):
    pass


# Paginated response model for lists of users
class UserList(BaseModel):
    items: List[User]
    total: int

    model_config = ConfigDict(from_attributes=True)
