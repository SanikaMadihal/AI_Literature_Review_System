from __future__ import annotations
from typing import Any

from pydantic import BaseModel, Field
from services.api.domain.interfaces.i_vector_repository import IVectorRepository
from services.api.infrastructure.embeddings.bge_m3_service import BGEM3Service


class SearchResult(BaseModel):
    paper_id: str = Field(...)
    chunk_index: int = Field(...)
    text: str = Field(...)
    score: float = Field(...)
    metadata: dict[str, Any] = Field(default_factory=dict)


class SemanticSearchUseCase:
    def __init__(self, vector_repo: IVectorRepository, embed_service: BGEM3Service | None = None) -> None:
        self.vector_repo = vector_repo
        self.embed_service = embed_service or BGEM3Service()

    async def execute(self, query: str, top_k: int = 10, filters: dict[str, Any] | None = None) -> list[SearchResult]:
        if not query:
            return []

        query_embedding = self.embed_service.embed_query(query)
        matches = await self.vector_repo.query_similar(query_embedding, top_k=top_k, filters=filters or {})
        return [SearchResult(**match) for match in matches]
