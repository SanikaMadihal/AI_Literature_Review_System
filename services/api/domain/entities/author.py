from __future__ import annotations
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class Author(BaseModel):
    id: Optional[str] = Field(None, description="UUID identifier")
    name: str = Field(..., description="Full author name")
    affiliation: Optional[str] = Field(None, description="Institutional affiliation")
    email: Optional[str] = Field(None, description="Contact email")
    orcid: Optional[str] = Field(None, description="ORCID identifier")
    paper_ids: List[str] = Field(
        default_factory=list,
        description="UUIDs of associated papers",
    )
    created_at: Optional[datetime] = Field(None, description="Creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")

    class Config:
        from_attributes = True
