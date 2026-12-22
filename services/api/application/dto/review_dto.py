from pydantic import BaseModel, Field
from typing import Optional, List, Dict
from uuid import UUID
from datetime import datetime

DEFAULT_SECTIONS = [
    "introduction",
    "methodology_comparison",
    "key_findings",
    "thematic_analysis",
    "trend_analysis",
    "research_gaps",
    "conclusion"
]

class ReviewRequest(BaseModel):
    query: str
    paper_ids: Optional[List[UUID]] = None
    max_papers: int = 50
    sections: List[str] = Field(default_factory=lambda: list(DEFAULT_SECTIONS))
    title: Optional[str] = None
    review_id: Optional[UUID] = None

class ReviewResponse(BaseModel):
    id: UUID
    title: str
    query: str
    sections: Dict[str, str]
    paper_count: int
    created_at: datetime
    status: str
    docx_path: Optional[str] = None
    pdf_path: Optional[str] = None

    class Config:
        from_attributes = True
