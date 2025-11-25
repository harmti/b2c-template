from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class TimeStampedModel(BaseModel):
    """Base model that includes created_at and updated_at timestamp fields."""

    created_at: datetime
    updated_at: Optional[datetime] = None
