from __future__ import annotations
from typing import Any

from fastapi import APIRouter, HTTPException

from shared.config import Settings
from services.api.application.use_cases.semantic_search import SearchResult, SemanticSearchUseCase
from services.api.infrastructure.embeddings.bge_m3_service import BGEM3Service
from services.api.infrastructure.repositories.chroma_vector_repo import ChromaVectorRepository
from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository

router = APIRouter(prefix="/search", tags=["search"])


def get_settings() -> Settings:
    return Settings()


def _normalize_database_url(database_url: str) -> str:
    return database_url.replace("postgresql+psycopg://", "postgresql://")


def _build_search_use_case(settings: Settings) -> SemanticSearchUseCase:
    return SemanticSearchUseCase(ChromaVectorRepository(settings), BGEM3Service())


@router.post("/semantic")
async def semantic_search(payload: dict) -> dict:
    query = payload.get("query", "")
    if not query:
        raise HTTPException(status_code=400, detail="Query is required")

    top_k = int(payload.get("top_k", 10))
    filters = payload.get("filters", {}) or {}
    settings = get_settings()
    use_case = _build_search_use_case(settings)
    results = await use_case.execute(query, top_k=top_k, filters=filters)

    return {"data": [result.dict() for result in results], "meta": {"query": query, "top_k": top_k}, "errors": []}


@router.post("/keyword")
async def keyword_search(payload: dict) -> dict:
    query = payload.get("query", "")
    if not query:
        raise HTTPException(status_code=400, detail="Query is required")

    fields = payload.get("fields", ["title", "abstract"]) or ["title", "abstract"]
    limit = int(payload.get("limit", 20))
    settings = get_settings()
    repo = PostgresPaperRepository(_normalize_database_url(settings.database_url))
    papers = await repo.keyword_search(query, fields=fields, limit=limit)

    results = [
        SearchResult(
            paper_id=paper.id or "",
            chunk_index=0,
            text=" ".join(
                getattr(paper, field, "") or "" for field in fields if hasattr(paper, field)
            ),
            score=1.0,
            metadata={"title": paper.title, "abstract": paper.abstract},
        )
        for paper in papers
    ]

    return {
        "data": [result.dict() for result in results],
        "meta": {"query": query, "fields": fields, "count": len(results)},
        "errors": [],
    }


@router.post("/hybrid")
async def hybrid_search(payload: dict) -> dict:
    query = payload.get("query", "")
    if not query:
        raise HTTPException(status_code=400, detail="Query is required")

    top_k = int(payload.get("top_k", 10))
    alpha = float(payload.get("alpha", 0.5))
    settings = get_settings()
    use_case = _build_search_use_case(settings)
    semantic_results = await use_case.execute(query, top_k=top_k, filters={})

    keyword_results: list[SearchResult] = []
    if alpha < 1.0:
        keyword_payload = {"query": query, "fields": payload.get("fields", ["title", "abstract"])}
        keyword_response = await keyword_search(keyword_payload)
        keyword_results = [SearchResult(**item) for item in keyword_response["data"]]

    if alpha >= 1.0 or not keyword_results:
        output = semantic_results
    elif alpha <= 0.0:
        output = keyword_results
    else:
        combined: dict[str, SearchResult] = {}
        for item in semantic_results:
            key = f"{item.paper_id}:{item.chunk_index}"
            combined[key] = SearchResult(
                **{**item.dict(), "score": item.score * alpha}
            )

        for item in keyword_results:
            key = f"{item.paper_id}:{item.chunk_index}"
            if key in combined:
                combined[key].score += item.score * (1.0 - alpha)
            else:
                combined[key] = SearchResult(
                    **{**item.dict(), "score": item.score * (1.0 - alpha)}
                )

        output = sorted(combined.values(), key=lambda item: item.score, reverse=True)[:top_k]

    return {
        "data": [result.dict() for result in output],
        "meta": {"query": query, "top_k": top_k, "alpha": alpha},
        "errors": [],
    }
