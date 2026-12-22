from __future__ import annotations
from datetime import datetime
from typing import List, Optional
from uuid import UUID
from pydantic import BaseModel, Field


class PaperAnalysis(BaseModel):
    id: UUID = Field(..., description="UUID identifier of the analysis")
    paper_id: UUID = Field(..., description="UUID identifier of the analyzed paper")
    summary: Optional[str] = Field(None, description="2-3 sentence summary of the paper")
    methodology: List[str] = Field(default_factory=list, description="List of methods/approaches used")
    datasets_used: List[str] = Field(default_factory=list, description="List of datasets mentioned")
    key_findings: List[str] = Field(default_factory=list, description="List of main findings")
    limitations: List[str] = Field(default_factory=list, description="List of stated limitations")
    future_work: List[str] = Field(default_factory=list, description="List of future directions mentioned")
    analyzed_at: datetime = Field(..., description="Timestamp of when the analysis was performed")
    model_used: str = Field(..., description="Name of the LLM model used for the analysis")

    model_config = {
        "protected_namespaces": (),
        "from_attributes": True
    }
