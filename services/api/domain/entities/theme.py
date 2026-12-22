from __future__ import annotations
from typing import List, Optional

from pydantic import BaseModel, Field


class Theme(BaseModel):
    id: Optional[str] = Field(None, description="UUID identifier")
    label: str = Field(..., description="Theme label")
    keywords: List[str] = Field(default_factory=list, description="Associated theme keywords")
    description: Optional[str] = Field(None, description="Theme description")
    paper_count: Optional[int] = Field(0, description="Number of papers belonging to this theme")

    class Config:
        from_attributes = True
