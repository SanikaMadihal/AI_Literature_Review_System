from __future__ import annotations
from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class LiteratureReview(BaseModel):
    id: Optional[str] = Field(None, description="UUID identifier")
    title: str = Field(..., description="Review title")
    query: str = Field(..., description="Seed query for literature review")
    sections: Dict[str, str] = Field(default_factory=dict, description="Structured review sections")
    paper_ids: List[str] = Field(default_factory=list, description="List of included paper UUIDs")
    docx_path: Optional[str] = Field(None, description="Generated DOCX export path")
    pdf_path: Optional[str] = Field(None, description="Generated PDF export path")
    status: str = Field("draft", description="Review status")
    created_at: Optional[datetime] = Field(None, description="Creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")

    class Config:
        from_attributes = True
