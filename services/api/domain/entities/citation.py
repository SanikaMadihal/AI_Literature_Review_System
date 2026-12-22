from __future__ import annotations
from pydantic import BaseModel, Field


class Citation(BaseModel):
    source_id: str = Field(..., description="UUID of the citing paper")
    target_id: str = Field(..., description="UUID of the cited paper")
    raw_ref: str = Field(..., description="Raw citation string")
    context: str = Field(..., description="Surrounding citation context")

    class Config:
        from_attributes = True
