from __future__ import annotations
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class ResearchGap(BaseModel):
    id: Optional[str] = Field(None, description="UUID identifier")
    description: str = Field(..., description="Research gap description")
    theme_id: Optional[str] = Field(None, description="Associated theme UUID")
    evidence: List[str] = Field(default_factory=list, description="Evidence excerpts or paper IDs")
    severity: str = Field(..., description="Gap severity level")
    created_at: Optional[datetime] = Field(None, description="Creation timestamp")

    class Config:
        from_attributes = True
