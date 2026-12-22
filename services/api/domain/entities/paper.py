from __future__ import annotations
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, validator


class Paper(BaseModel):
    id: Optional[str] = Field(None, description="UUID identifier")
    source: str = Field(..., description="Data source: pdf_upload, openalex, arxiv")
    external_id: Optional[str] = Field(None, description="Source-specific external identifier")
    title: str = Field(..., description="Canonical paper title")
    abstract: Optional[str] = Field(None, description="Paper abstract")
    year: Optional[int] = Field(None, description="Publication year")
    venue: Optional[str] = Field(None, description="Publication venue")
    doi: Optional[str] = Field(None, description="DOI")
    url: Optional[str] = Field(None, description="Canonical URL")
    pdf_path: Optional[str] = Field(None, description="Local PDF storage path")
    full_text: Optional[str] = Field(None, description="Extracted full text")
    language: str = Field("en", description="Language code")
    created_at: Optional[datetime] = Field(None, description="Creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")

    @validator("doi")
    def normalize_doi(cls, value: Optional[str]) -> Optional[str]:
        if value:
            return value.strip().lower()
        return value

    class Config:
        from_attributes = True
