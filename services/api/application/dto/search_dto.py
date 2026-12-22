from pydantic import BaseModel
from typing import Any


class SearchRequest(BaseModel):
    query: str
    limit: int = 10


class SearchResult(BaseModel):
    id: str
    score: float
    metadata: dict[str, Any]
