from pydantic import BaseModel
from typing import Optional


class PaperCreateRequest(BaseModel):
    source: str
    external_id: Optional[str] = None
    title: str
    abstract: Optional[str] = None


class PaperResponse(BaseModel):
    id: str
    source: str
    external_id: Optional[str] = None
    title: str
    abstract: Optional[str] = None
