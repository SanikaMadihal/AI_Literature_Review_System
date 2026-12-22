import tempfile
from pathlib import Path
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from uuid import UUID
from services.api.domain.entities.paper_analysis import PaperAnalysis
from services.api.application.use_cases.understand_paper import UnderstandPaperUseCase
from services.api.infrastructure.llm.ollama_service import OllamaService

from services.api.infrastructure.repositories.postgres_paper_repo import PostgresPaperRepository
from services.worker.tasks.ingest_task import ingest_papers
from shared.config import Settings
from shared.exceptions import NotFoundError

router = APIRouter(prefix="/api/v1/papers", tags=["papers"])


def get_settings() -> Settings:
    return Settings()


def _normalize_database_url(database_url: str) -> str:
    return database_url.replace("postgresql+psycopg://", "postgresql://")


def get_paper_repo(settings: Settings) -> PostgresPaperRepository:
    return PostgresPaperRepository(_normalize_database_url(settings.database_url))


@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_papers(file: UploadFile = File(...), settings: Settings = Depends(get_settings)) -> dict:
    if file.content_type != "application/pdf":
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Only PDF upload is supported")

    upload_dir = Path(tempfile.gettempdir())
    saved_path = upload_dir / f"lit_review_upload_{uuid4().hex}.pdf"
    contents = await file.read()
    saved_path.write_bytes(contents)

    task = ingest_papers.delay("pdf_upload", {"file_path": str(saved_path)})
    return {"data": {"task_id": task.id, "status": "accepted"}, "meta": {}, "errors": []}


from pydantic import BaseModel

class OpenAlexFetchRequest(BaseModel):
    query: Optional[str] = None
    doi: Optional[str] = None
    limit: Optional[int] = None

class ArXivFetchRequest(BaseModel):
    arxiv_id: Optional[str] = None
    query: Optional[str] = None
    limit: Optional[int] = None


@router.post("/fetch/openalex", status_code=status.HTTP_202_ACCEPTED)
async def fetch_openalex(req: OpenAlexFetchRequest, settings: Settings = Depends(get_settings)) -> dict:
    if not req.query and not req.doi:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Query or DOI is required")

    payload = {"query": req.query, "doi": req.doi}
    task = ingest_papers.delay("openalex", payload)
    return {"data": {"task_id": task.id, "status": "accepted"}, "meta": {}, "errors": []}


@router.post("/fetch/arxiv", status_code=status.HTTP_202_ACCEPTED)
async def fetch_arxiv(req: ArXivFetchRequest, settings: Settings = Depends(get_settings)) -> dict:
    if not req.arxiv_id and not req.query:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="arxiv_id or query is required")

    payload = {"arxiv_id": req.arxiv_id, "query": req.query}
    task = ingest_papers.delay("arxiv", payload)
    return {"data": {"task_id": task.id, "status": "accepted"}, "meta": {}, "errors": []}


@router.get("")
async def list_papers(
    source: Optional[str] = Query(None),
    year: Optional[int] = Query(None),
    title: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    settings: Settings = Depends(get_settings),
) -> dict:
    repo = get_paper_repo(settings)
    papers = await repo.list_all({"source": source, "year": year, "title": title, "limit": limit, "offset": offset})
    return {
        "data": [paper.dict() for paper in papers],
        "meta": {"limit": limit, "offset": offset, "count": len(papers)},
        "errors": [],
    }


@router.get("/{paper_id}")
async def get_paper(paper_id: str, settings: Settings = Depends(get_settings)) -> dict:
    repo = get_paper_repo(settings)
    paper = await repo.get_by_id(paper_id)
    if paper is None:
        raise NotFoundError(f"Paper not found: {paper_id}")
    return {"data": paper.dict(), "meta": {}, "errors": []}


@router.delete("/{paper_id}")
async def delete_paper(paper_id: str, settings: Settings = Depends(get_settings)) -> dict:
    repo = get_paper_repo(settings)
    paper = await repo.get_by_id(paper_id)
    if paper is None:
        raise NotFoundError(f"Paper not found: {paper_id}")
    await repo.delete(paper_id)
    return {"data": {"deleted": paper_id}, "meta": {}, "errors": []}


def get_ollama_service(settings: Settings = Depends(get_settings)) -> OllamaService:
    return OllamaService(settings)


def get_understand_paper_use_case(
    llm: OllamaService = Depends(get_ollama_service),
    repo: PostgresPaperRepository = Depends(get_paper_repo)
) -> UnderstandPaperUseCase:
    return UnderstandPaperUseCase(llm, repo)


@router.post("/{paper_id}/analyze", response_model=PaperAnalysis)
async def analyze_paper(
    paper_id: UUID,
    use_case: UnderstandPaperUseCase = Depends(get_understand_paper_use_case)
) -> PaperAnalysis:
    """Trigger LLM-based analysis on a paper."""
    try:
        return await use_case.execute(paper_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/{paper_id}/analysis", response_model=PaperAnalysis)
async def get_paper_analysis(
    paper_id: UUID,
    settings: Settings = Depends(get_settings)
) -> PaperAnalysis:
    """Get existing LLM analysis for a paper."""
    repo = get_paper_repo(settings)
    analysis = await repo.get_analysis(paper_id)
    if analysis is None:
        raise HTTPException(
            status_code=404,
            detail=f"No analysis found for paper: {paper_id}"
        )
    return analysis
